"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";

import { EvidenceList } from "@/components/layout/evidence-list";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { CodeEditor } from "@/components/ui/code-editor";
import { DatePicker } from "@/components/ui/date-picker";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  EmptyActionGroup,
  EmptyState,
  LoadingState,
} from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import type { StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import {
  checkStrategyVersionHealth,
  createPythonStrategy,
  fetchResearchArtifactJson,
  fetchStrategyVersionHealthChecks,
  updateStrategyVersionLifecycle,
} from "@/lib/api/research";
import { runDataJob } from "@/lib/api/data";
import type { BacktestRunRead } from "@/types/backtest";
import type { JobStatus } from "@/types/job";
import type {
  FactorModelReleaseCreate,
  FactorModelReleaseRead,
  ResearchHistoryItemRead,
  ResearchRunRead,
  RunArtifactRead,
} from "@/types/research";
import type {
  StrategyHealthCheckRead,
  StrategyRead,
  StrategyRunRead,
  StrategyVersionRead,
} from "@/types/strategy";

import {
  formatDateTime,
  formatPercent,
  metricText,
  runStatusText,
  runTypeText,
  symbolsText,
} from "./research-format";
import {
  ResearchEquityChart,
  ResearchMonthlyHeatmap,
  ResearchParameterChart,
  ResearchValidationChart,
} from "./research-analysis-charts";
import { QlibWorkflowPanel } from "./qlib-workflow-panel";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";
import { isActiveJob, usePythonResearchJobs } from "./use-python-research-jobs";

type ResearchStrategyPanelProps = {
  accessToken: string;
  strategies: StrategyRead[];
  onStrategiesChanged?: (strategyCode: string) => Promise<void>;
  selectedStrategyCode: string;
  selectedMarketCode: string;
  selectedSymbol: string;
  runs: StrategyRunRead[];
  backtests: BacktestRunRead[];
};

type ArtifactPreviewState = {
  artifact: RunArtifactRead;
  title: string;
  content: unknown;
  error: string | null;
  loading: boolean;
};

const researchDataHref = "/data/items?dataset=cn_a_daily_bars";
const defaultPythonStrategyDataItems = ["cn_a_daily_bars", "llm_announcement_factors"];
const defaultPythonParameters = { lookback: 2, target_weight: 1 };
const defaultPythonParameterGrid = { target_weight: [0.3, 0.6, 1] };

export function ResearchStrategyPanel({
  accessToken,
  strategies,
  onStrategiesChanged,
  selectedStrategyCode,
  selectedMarketCode,
  selectedSymbol,
  runs,
  backtests,
}: ResearchStrategyPanelProps) {
  const [pythonCode, setPythonCode] = useState(() => defaultPythonStrategyCode(selectedSymbol));
  const [pythonStrategyCode, setPythonStrategyCode] = useState("python_research_strategy");
  const [pythonStrategyName, setPythonStrategyName] = useState("Python 研究策略");
  const [pythonStrategyVersion, setPythonStrategyVersion] = useState("v1");
  const [dataItemsInput, setDataItemsInput] = useState(
    defaultPythonStrategyDataItems.join("\n"),
  );
  const [pythonParametersInput, setPythonParametersInput] = useState(() =>
    JSON.stringify(defaultPythonParameters, null, 2),
  );
  const [pythonParameterGridInput, setPythonParameterGridInput] = useState(() =>
    JSON.stringify(defaultPythonParameterGrid, null, 2),
  );
  const [pythonScanSortMetric, setPythonScanSortMetric] = useState("total_return");
  const [vectorizedShortlistSize, setVectorizedShortlistSize] = useState("5");
  const [validationTrainingDays, setValidationTrainingDays] = useState("252");
  const [validationTestDays, setValidationTestDays] = useState("63");
  const [validationStepDays, setValidationStepDays] = useState("63");
  const [validationMinimumFolds, setValidationMinimumFolds] = useState("3");
  const [strategyPromotionNote, setStrategyPromotionNote] = useState(
    "双路径扫描、样本外收益、成本压力与双引擎证据均已复核。",
  );
  const [market, setMarket] = useState(selectedMarketCode || "CN");
  const [symbols, setSymbols] = useState(selectedSymbol || "600000.SS");
  const [startDate, setStartDate] = useState("2026-01-01");
  const [endDate, setEndDate] = useState("2026-05-15");
  const [initialCash, setInitialCash] = useState("100000");
  const [savedPythonStrategy, setSavedPythonStrategy] = useState<StrategyRead | null>(null);
  const [pythonBacktestError, setPythonBacktestError] = useState<string | null>(null);
  const [dataDependencySyncMessage, setDataDependencySyncMessage] = useState<string | null>(null);
  const [dataDependencySyncError, setDataDependencySyncError] = useState<string | null>(null);
  const [syncingDataItemCode, setSyncingDataItemCode] = useState<string | null>(null);
  const [isSavingPythonStrategy, setIsSavingPythonStrategy] = useState(false);
  const [artifactPreview, setArtifactPreview] =
    useState<ArtifactPreviewState | null>(null);
  const {
    activeJob,
    backtestResult: pythonBacktestResult,
    parameterScanResult: pythonParameterScanResult,
    vectorizedScanResult: pythonVectorizedScanResult,
    strategyValidationResult: pythonStrategyValidationResult,
    qlibWorkflowResult,
    researchRun,
    researchRuns,
    researchHistory,
    factorModelReleases,
    isBacktestRunning: isRunningPythonBacktest,
    isParameterScanRunning: isScanningPythonParameters,
    isVectorizedScanRunning: isRunningVectorizedScan,
    isStrategyValidationRunning: isRunningStrategyValidation,
    isQlibWorkflowRunning,
    isCancelling,
    isLoadingArtifact,
    isReviewing,
    isPublishingFactorModel,
    isPromotingStrategy,
    strategyPromotion,
    error: researchJobError,
    clearError: clearResearchJobError,
    submitBacktest,
    submitParameterScan,
    submitVectorizedScan,
    submitStrategyValidation,
    submitQlibWorkflow,
    cancelActiveJob,
    submitResearchReview,
    publishResearchFactorModel,
    promoteResearchStrategyVersion,
  } = usePythonResearchJobs(accessToken);
  const activeResearchOperation = isRunningPythonBacktest
      ? "Python 回测正在运行"
    : isSavingPythonStrategy
      ? "策略版本正在保存"
      : isPromotingStrategy
        ? "策略版本正在晋级"
      : isScanningPythonParameters
        ? "参数扫描正在运行"
        : isRunningVectorizedScan
          ? "向量化快速扫描正在运行"
        : isRunningStrategyValidation
          ? "滚动策略验收正在运行"
        : isQlibWorkflowRunning
          ? "Qlib 原生工作流正在运行"
        : isLoadingArtifact
          ? "研究制品正在载入"
        : syncingDataItemCode
          ? "数据依赖正在同步"
          : null;
  const isResearchOperationRunning = activeResearchOperation !== null;
  const visibleResearchError = pythonBacktestError ?? researchJobError;
  const selectedStrategy =
    strategies.find((strategy) => strategy.code === selectedStrategyCode) ?? strategies[0] ?? null;
  const selectedStrategyBacktests = selectedStrategy
    ? backtests.filter((run) => run.strategy_code === selectedStrategy.code)
    : backtests;
  const visibleBacktests =
    selectedStrategyBacktests.length > 0 ? selectedStrategyBacktests : backtests;
  const pythonStrategyDataItems = parsePythonStrategyDataItems(dataItemsInput);
  const promotableValidationRun =
    researchRun?.run_type === "python_strategy_validation" &&
    researchRun.quality_policy_version ===
      "personal-medium-low-frequency-validation-v2"
      ? researchRun
      : null;
  const matchingExplorationRun = promotableValidationRun
    ? researchRuns.find(
        (run) =>
          run.run_type === "python_vectorized_scan" &&
          run.code_hash === promotableValidationRun.code_hash &&
          run.market === promotableValidationRun.market &&
          run.review_status === "approved" &&
          run.quality_status === "review" &&
          run.quality_policy_version ===
            "personal-medium-low-frequency-vectorized-scan-v1",
      ) ?? null
    : null;

  async function runPythonBacktest() {
    const parsedSymbols = parseSymbolInput(symbols);
    if (!parsedSymbols.length) {
      setPythonBacktestError("请至少填写一个回测标的。");
      return;
    }
    if (!pythonStrategyDataItems.length) {
      setPythonBacktestError("请至少填写一个依赖数据项。");
      return;
    }
    const parsedParameters = parseJsonObject(pythonParametersInput, "策略参数");
    if (!parsedParameters.ok) {
      setPythonBacktestError(parsedParameters.message);
      return;
    }

    setPythonBacktestError(null);
    clearResearchJobError();
    try {
      await submitBacktest({
        name: "Python 动量验证",
        code: pythonCode,
        market,
        symbols: parsedSymbols,
        start_date: startDate,
        end_date: endDate,
        initial_cash: initialCash,
        data_items: pythonStrategyDataItems,
        parameters: parsedParameters.value,
      });
      setDataDependencySyncMessage(null);
      setDataDependencySyncError(null);
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "Python 回测运行失败。",
      );
    }
  }

  async function handleRunPythonBacktest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runPythonBacktest();
  }

  async function handleSavePythonStrategy() {
    if (!pythonStrategyCode.trim() || !pythonStrategyName.trim()) {
      setPythonBacktestError("请填写策略代码和策略名称。");
      return;
    }
    if (!pythonStrategyDataItems.length) {
      setPythonBacktestError("请至少填写一个依赖数据项。");
      return;
    }
    const parsedParameters = parseJsonObject(pythonParametersInput, "策略参数");
    if (!parsedParameters.ok) {
      setPythonBacktestError(parsedParameters.message);
      return;
    }

    setIsSavingPythonStrategy(true);
    setPythonBacktestError(null);
    try {
      const strategy = await createPythonStrategy(accessToken, {
        code: pythonStrategyCode.trim(),
        name: pythonStrategyName.trim(),
        description: "通过策略验证工作台保存的 Python 策略。",
        version: pythonStrategyVersion.trim() || "v1",
        source_code: pythonCode,
        parameters: parsedParameters.value,
        data_items: pythonStrategyDataItems,
      });
      setSavedPythonStrategy(strategy);
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "Python 策略保存失败。",
      );
    } finally {
      setIsSavingPythonStrategy(false);
    }
  }

  async function handlePromoteStrategyVersion() {
    if (!promotableValidationRun) {
      setPythonBacktestError("当前结果不是可晋级的 v2 样本外验收运行。");
      return;
    }
    if (
      promotableValidationRun.review_status !== "approved" ||
      promotableValidationRun.quality_status !== "ready"
    ) {
      setPythonBacktestError("请先批准通过质量门禁的 v2 样本外验收运行。");
      return;
    }
    if (!matchingExplorationRun) {
      setPythonBacktestError(
        "没有找到同一源码、已批准且三重审计通过的双路径向量化扫描。",
      );
      return;
    }
    if (strategyPromotionNote.trim().length < 5) {
      setPythonBacktestError("晋级说明至少需要 5 个字符。");
      return;
    }
    setPythonBacktestError(null);
    clearResearchJobError();
    try {
      await promoteResearchStrategyVersion(promotableValidationRun, {
        exploration_research_run_id: matchingExplorationRun.id,
        strategy_code: pythonStrategyCode.trim() || "python_research_strategy",
        strategy_name: pythonStrategyName.trim() || "Python 研究策略",
        version: pythonStrategyVersion.trim() || "v1",
        note: strategyPromotionNote.trim(),
      });
      try {
        await onStrategiesChanged?.(
          pythonStrategyCode.trim() || "python_research_strategy",
        );
      } catch {
        setPythonBacktestError(
          "策略版本已经晋级，但策略列表刷新失败；重新进入页面即可恢复。",
        );
      }
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "策略版本晋级失败。",
      );
    }
  }

  async function handleScanPythonParameters() {
    const parsedSymbols = parseSymbolInput(symbols);
    if (!parsedSymbols.length) {
      setPythonBacktestError("请至少填写一个回测标的。");
      return;
    }
    if (!pythonStrategyDataItems.length) {
      setPythonBacktestError("请至少填写一个依赖数据项。");
      return;
    }
    const parsedParameters = parseJsonObject(pythonParametersInput, "策略参数");
    if (!parsedParameters.ok) {
      setPythonBacktestError(parsedParameters.message);
      return;
    }
    const parsedParameterGrid = parseParameterGrid(pythonParameterGridInput);
    if (!parsedParameterGrid.ok) {
      setPythonBacktestError(parsedParameterGrid.message);
      return;
    }

    setPythonBacktestError(null);
    clearResearchJobError();
    try {
      await submitParameterScan({
        name: "Python 参数扫描",
        code: pythonCode,
        market,
        symbols: parsedSymbols,
        start_date: startDate,
        end_date: endDate,
        initial_cash: initialCash,
        data_items: pythonStrategyDataItems,
        parameters: parsedParameters.value,
        parameter_grid: parsedParameterGrid.value,
        sort_metric: pythonScanSortMetric.trim() || "total_return",
      });
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "Python 参数扫描失败。",
      );
    }
  }

  async function handleRunStrategyValidation() {
    const parsedSymbols = parseSymbolInput(symbols);
    if (!parsedSymbols.length) {
      setPythonBacktestError("请至少填写一个回测标的。");
      return;
    }
    if (!pythonStrategyDataItems.length) {
      setPythonBacktestError("请至少填写一个依赖数据项。");
      return;
    }
    const parsedParameters = parseJsonObject(pythonParametersInput, "策略参数");
    if (!parsedParameters.ok) {
      setPythonBacktestError(parsedParameters.message);
      return;
    }
    const parsedParameterGrid = parseParameterGrid(pythonParameterGridInput);
    if (!parsedParameterGrid.ok) {
      setPythonBacktestError(parsedParameterGrid.message);
      return;
    }
    const validationConfiguration = parseValidationConfiguration({
      trainingDays: validationTrainingDays,
      testDays: validationTestDays,
      stepDays: validationStepDays,
      minimumFolds: validationMinimumFolds,
    });
    if (!validationConfiguration.ok) {
      setPythonBacktestError(validationConfiguration.message);
      return;
    }

    setPythonBacktestError(null);
    clearResearchJobError();
    try {
      await submitStrategyValidation({
        name: "Python 策略滚动验收",
        code: pythonCode,
        market,
        symbols: parsedSymbols,
        start_date: startDate,
        end_date: endDate,
        initial_cash: initialCash,
        data_items: pythonStrategyDataItems,
        parameters: parsedParameters.value,
        parameter_grid: parsedParameterGrid.value,
        sort_metric: pythonScanSortMetric.trim() || "total_return",
        training_days: validationConfiguration.value.trainingDays,
        test_days: validationConfiguration.value.testDays,
        step_days: validationConfiguration.value.stepDays,
        minimum_folds: validationConfiguration.value.minimumFolds,
        anchored_training: false,
        cost_multipliers: [1, 1.5, 2],
      });
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "策略滚动验收失败。",
      );
    }
  }

  async function handleRunVectorizedScan() {
    const parsedSymbols = parseSymbolInput(symbols);
    if (!parsedSymbols.length) {
      setPythonBacktestError("请至少填写一个回测标的。");
      return;
    }
    if (!pythonStrategyDataItems.length) {
      setPythonBacktestError("请至少填写一个依赖数据项。");
      return;
    }
    const parsedParameters = parseJsonObject(pythonParametersInput, "策略参数");
    if (!parsedParameters.ok) {
      setPythonBacktestError(parsedParameters.message);
      return;
    }
    const parsedParameterGrid = parseParameterGrid(pythonParameterGridInput);
    if (!parsedParameterGrid.ok) {
      setPythonBacktestError(parsedParameterGrid.message);
      return;
    }
    const shortlistSize = Number(vectorizedShortlistSize);
    if (
      !Number.isInteger(shortlistSize) ||
      shortlistSize < 1 ||
      shortlistSize > 20
    ) {
      setPythonBacktestError("精确复排短名单必须是 1 到 20 之间的整数。");
      return;
    }

    setPythonBacktestError(null);
    clearResearchJobError();
    try {
      await submitVectorizedScan({
        name: "Python 纯目标权重快速扫描",
        code: pythonCode,
        market,
        symbols: parsedSymbols,
        start_date: startDate,
        end_date: endDate,
        initial_cash: initialCash,
        data_items: pythonStrategyDataItems,
        parameters: parsedParameters.value,
        parameter_grid: parsedParameterGrid.value,
        sort_metric: pythonScanSortMetric.trim() || "total_return",
        shortlist_size: shortlistSize,
      });
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "向量化快速扫描失败。",
      );
    }
  }

  function handleLoadVectorizedTemplate() {
    const targetSymbol = parseSymbolInput(symbols)[0] || selectedSymbol || "600000.SS";
    setPythonCode(vectorizedTargetWeightStrategyCode(targetSymbol));
    setDataItemsInput("cn_a_daily_bars");
    setPythonParametersInput(
      JSON.stringify({ slow_window: 40, target_weight: 1 }, null, 2),
    );
    setPythonParameterGridInput(
      JSON.stringify(
        {
          slow_window: [40, 60, 90],
          target_weight: [0.8, 1],
        },
        null,
        2,
      ),
    );
    setPythonStrategyName("周频趋势双路径策略");
    setPythonBacktestError(null);
    clearResearchJobError();
  }

  async function handleCancelResearchJob() {
    try {
      await cancelActiveJob();
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "取消研究任务失败。",
      );
    }
  }

  async function handleSyncDailyBarsDependency() {
    const parsedSymbols = parseSymbolInput(symbols);
    if (!parsedSymbols.length) {
      setDataDependencySyncError("请先填写需要补齐行情的标的。");
      return;
    }

    setSyncingDataItemCode("cn_a_daily_bars");
    setDataDependencySyncMessage(null);
    setDataDependencySyncError(null);
    try {
      const job = await runDataJob(accessToken, {
        job_code: "manual_cn_a_daily_bars_sync",
        provider_code: "tushare",
        dataset: "cn_a_daily_bars",
        market: syncMarketCode(market),
        symbols: parsedSymbols.map(toAshareSyncSymbol),
        job_type: "manual_sync",
        execute_now: true,
        params: {
          start: startDate,
          end: endDate,
        },
      });
      setDataDependencySyncMessage(
        job.status === "queued"
          ? "行情同步任务已排队：等待 worker 执行。请在任务完成后重新运行 Python 回测刷新数据依赖核验。"
          : `行情同步任务完成：读取 ${job.records_fetched} 条，新增 ${job.records_inserted} 条，更新 ${job.records_updated} 条。请重新运行 Python 回测刷新数据依赖核验。`,
      );
    } catch (error: unknown) {
      setDataDependencySyncError(error instanceof Error ? error.message : "行情同步任务执行失败。");
    } finally {
      setSyncingDataItemCode(null);
    }
  }

  async function handlePreviewArtifact(
    artifact: RunArtifactRead,
    title: string,
  ) {
    setArtifactPreview({
      artifact,
      title,
      content: null,
      error: null,
      loading: true,
    });
    try {
      const content = await fetchResearchArtifactJson<unknown>(
        accessToken,
        artifact,
      );
      setArtifactPreview({
        artifact,
        title,
        content,
        error: null,
        loading: false,
      });
    } catch (error: unknown) {
      setArtifactPreview({
        artifact,
        title,
        content: null,
        error:
          error instanceof Error
            ? error.message
            : "研究制品读取失败，请稍后重试。",
        loading: false,
      });
    }
  }

  return (
    <>
      <ResearchSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-5">
          <ResearchMetric label="策略" value={strategies.length} />
          <ResearchMetric label="运行记录" value={runs.length} />
          <ResearchMetric label="最近回测" value={backtests.length} />
          <ResearchMetric
            label="当前策略"
            value={selectedStrategy?.code ?? "-"}
          />
        </div>
      </ResearchSection>

      <ResearchSection
        description="用官方 DatasetH、Model、Recorder 与 SignalRecord 在冻结数据快照上完成可复现建模；输出进入统一研究制品与人工复核流程，不把 Qlib 组合回测当作生产交易证据。"
        title="Qlib 原生因子工作流"
      >
        <QlibWorkflowPanel
          defaultEndDate={endDate}
          defaultMarket={market}
          defaultSymbols={symbols}
          disabled={isResearchOperationRunning}
          externalError={
            activeJob?.job_type === "qlib_workflow" ? researchJobError : null
          }
          isRunning={isQlibWorkflowRunning}
          onSubmit={submitQlibWorkflow}
          result={qlibWorkflowResult}
        />
      </ResearchSection>

      <ResearchSection
        description="在同一个工作台里编辑 Python 策略、读取 WealthQuant 数据项并发起持久化回测；关闭页面不影响执行，重新进入后可恢复任务与结果。"
        title="Python 量化研发工作台"
      >
        <div className="grid gap-4 2xl:grid-cols-[minmax(0,1.3fr)_420px]">
          <form className="flex flex-col gap-4" onSubmit={handleRunPythonBacktest}>
            <Field>
              <FieldLabel htmlFor="python-strategy-code">Python 策略代码</FieldLabel>
              <CodeEditor
                ariaLabel="Python 策略代码"
                id="python-strategy-code"
                minHeight={360}
                onChange={setPythonCode}
                value={pythonCode}
              />
              <FieldDescription>
                支持 `history`、`attribute_history`、`get_current_data`、`data_items`、`llm_factor`、
                `get_price`、`order_target`、`order_value`、`order_target_value`、
                `order_shares`、`order_target_percent`、`run_daily`、`run_weekly`、
                `run_monthly`、`before_trading_start`、`after_trading_end`、
                `context.portfolio`、`record` 和 `record_factor`。可用 `print()` 写入受限执行日志。
              </FieldDescription>
            </Field>

            <Field>
              <FieldLabel htmlFor="python-backtest-data-items">依赖数据项</FieldLabel>
              <Textarea
                className="min-h-[78px] font-mono text-sm leading-6"
                id="python-backtest-data-items"
                value={dataItemsInput}
                onChange={(event) => setDataItemsInput(event.target.value)}
              />
              <FieldDescription>
                每行或用逗号填写一个数据项，回测和保存策略版本都会记录这组依赖，便于复现和审计。
              </FieldDescription>
            </Field>

            <FieldGroup className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_220px_180px]">
              <Field>
                <FieldLabel htmlFor="python-backtest-parameters">策略参数</FieldLabel>
                <Textarea
                  className="min-h-[124px] font-mono text-sm leading-6"
                  id="python-backtest-parameters"
                  value={pythonParametersInput}
                  onChange={(event) => setPythonParametersInput(event.target.value)}
                />
                <FieldDescription>
                  JSON 对象会注入 <code>context.parameters</code>，也可通过{" "}
                  <code>parameter(&quot;target_weight&quot;)</code> 读取。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-parameter-grid">参数扫描网格</FieldLabel>
                <Textarea
                  className="min-h-[124px] font-mono text-sm leading-6"
                  id="python-backtest-parameter-grid"
                  value={pythonParameterGridInput}
                  onChange={(event) => setPythonParameterGridInput(event.target.value)}
                />
                <FieldDescription>
                  每个 key 对应候选值数组，用于批量回测并比较候选组合。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-scan-sort-metric">扫描排序指标</FieldLabel>
                <Input
                  id="python-backtest-scan-sort-metric"
                  value={pythonScanSortMetric}
                  onChange={(event) => setPythonScanSortMetric(event.target.value)}
                />
                <FieldDescription>
                  可填写 `total_return`、`sharpe_ratio`、`annualized_return` 等指标。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="python-vectorized-shortlist-size">
                  精确复排数量
                </FieldLabel>
                <Input
                  id="python-vectorized-shortlist-size"
                  inputMode="numeric"
                  value={vectorizedShortlistSize}
                  onChange={(event) =>
                    setVectorizedShortlistSize(event.target.value)
                  }
                />
                <FieldDescription>
                  vectorbt 初筛后交给事件引擎复排的候选数，支持 1–20。
                </FieldDescription>
              </Field>
            </FieldGroup>

            <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <Field>
                <FieldLabel htmlFor="strategy-validation-training-days">
                  训练窗口（交易日）
                </FieldLabel>
                <Input
                  id="strategy-validation-training-days"
                  inputMode="numeric"
                  value={validationTrainingDays}
                  onChange={(event) => setValidationTrainingDays(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="strategy-validation-test-days">
                  样本外窗口（交易日）
                </FieldLabel>
                <Input
                  id="strategy-validation-test-days"
                  inputMode="numeric"
                  value={validationTestDays}
                  onChange={(event) => setValidationTestDays(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="strategy-validation-step-days">
                  滚动步长（交易日）
                </FieldLabel>
                <Input
                  id="strategy-validation-step-days"
                  inputMode="numeric"
                  value={validationStepDays}
                  onChange={(event) => setValidationStepDays(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="strategy-validation-minimum-folds">
                  最少样本外窗口
                </FieldLabel>
                <Input
                  id="strategy-validation-minimum-folds"
                  inputMode="numeric"
                  value={validationMinimumFolds}
                  onChange={(event) => setValidationMinimumFolds(event.target.value)}
                />
              </Field>
              <FieldDescription className="md:col-span-2 xl:col-span-4">
                正式验收会在每个训练窗口内重新选择参数，再运行完全隔离的样本外窗口；
                同时按 1×、1.5×、2× 策略费用与滑点执行成本压力。默认要求至少 3 个样本外窗口。
              </FieldDescription>
            </FieldGroup>

            <FieldGroup className="grid gap-3 md:grid-cols-4">
              <Field>
                <FieldLabel htmlFor="python-strategy-save-code">策略代码</FieldLabel>
                <Input
                  id="python-strategy-save-code"
                  value={pythonStrategyCode}
                  onChange={(event) => setPythonStrategyCode(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-strategy-save-name">策略名称</FieldLabel>
                <Input
                  id="python-strategy-save-name"
                  value={pythonStrategyName}
                  onChange={(event) => setPythonStrategyName(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-strategy-save-version">版本</FieldLabel>
                <Input
                  id="python-strategy-save-version"
                  value={pythonStrategyVersion}
                  onChange={(event) => setPythonStrategyVersion(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-market">市场</FieldLabel>
                <Input
                  id="python-backtest-market"
                  value={market}
                  onChange={(event) => setMarket(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-symbols">标的</FieldLabel>
                <Input
                  id="python-backtest-symbols"
                  value={symbols}
                  onChange={(event) => setSymbols(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-start">开始日期</FieldLabel>
                <DatePicker
                  aria-label="选择回测开始日期"
                  id="python-backtest-start"
                  value={startDate}
                  onChange={setStartDate}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-end">结束日期</FieldLabel>
                <DatePicker
                  aria-label="选择回测结束日期"
                  id="python-backtest-end"
                  value={endDate}
                  onChange={setEndDate}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-cash">初始资金</FieldLabel>
                <Input
                  id="python-backtest-cash"
                  inputMode="decimal"
                  value={initialCash}
                  onChange={(event) => setInitialCash(event.target.value)}
                />
              </Field>
            </FieldGroup>

            {visibleResearchError ? (
              <Alert className="border-danger/25 text-danger">
                <AlertDescription>
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <span>{visibleResearchError}</span>
                    <Button asChild className="shrink-0" size="sm" variant="outline">
                      <Link href={researchDataHref}>核对数据依赖</Link>
                    </Button>
                  </div>
                </AlertDescription>
              </Alert>
            ) : null}

            {activeResearchOperation ? (
              <Alert className="border-primary/30 bg-primary/5">
                <AlertDescription>
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex flex-col gap-1">
                      <span>
                        {activeResearchOperation}。任务完成前已暂停其它研究提交，避免重复运行和结果覆盖。
                      </span>
                      {activeJob && isActiveJob(activeJob) ? (
                        <span className="text-xs text-muted-foreground">
                          任务 {activeJob.id.slice(0, 8)} · {researchJobStatusText(activeJob.status)} ·
                          进度 {activeJob.progress}% · 第 {Math.max(activeJob.attempt, 1)}/
                          {activeJob.max_attempts} 次尝试
                          {activeJob.current_step
                            ? ` · ${researchJobStepText(activeJob.current_step)}`
                            : ""}
                        </span>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <StatusPill tone="neutral">处理中</StatusPill>
                      {activeJob && isActiveJob(activeJob) ? (
                        <Button
                          disabled={isCancelling}
                          size="sm"
                          type="button"
                          variant="outline"
                          onClick={() => {
                            void handleCancelResearchJob();
                          }}
                        >
                          {isCancelling ? "正在取消..." : "取消任务"}
                        </Button>
                      ) : null}
                    </div>
                  </div>
                </AlertDescription>
              </Alert>
            ) : null}

            {activeJob && !activeResearchOperation ? (
              <Alert>
                <AlertDescription>
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex flex-col gap-1">
                      <span>
                        最近研究任务 {activeJob.id.slice(0, 8)} ·{" "}
                        {researchJobStatusText(activeJob.status)}
                        {activeJob.finished_at
                          ? ` · 完成于 ${formatDateTime(activeJob.finished_at)}`
                          : ""}
                      </span>
                      {activeJob.domain_run_id ? (
                        <>
                          <span className="text-xs text-muted-foreground">
                            正式研究记录 {activeJob.domain_run_id.slice(0, 8)}
                            {researchRun
                              ? ` · ${researchReviewStatusText(researchRun.review_status)} · ${researchRun.artifacts.length} 个制品 · 环境 ${researchRun.environment_hash.slice(0, 8)}`
                              : " · 已持久化"}
                          </span>
                          {researchRun?.review_note ? (
                            <span className="text-xs text-muted-foreground">
                              复核说明：{researchRun.review_note}
                            </span>
                          ) : null}
                        </>
                      ) : null}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusPill tone={researchJobStatusTone(activeJob.status)}>
                        {researchJobStatusText(activeJob.status)}
                      </StatusPill>
                      {researchRun ? (
                        <>
                          <ResearchRunReviewControls
                            isSubmitting={isReviewing}
                            onSubmit={(status, note) =>
                              submitResearchReview(researchRun, status, note)
                            }
                            researchRun={researchRun}
                          />
                          <FactorModelPublishControls
                            isSubmitting={isPublishingFactorModel}
                            onSubmit={(payload) =>
                              publishResearchFactorModel(researchRun, payload)
                            }
                            release={factorModelReleases.find(
                              (item) => item.research_run_id === researchRun.id,
                            )}
                            researchRun={researchRun}
                          />
                        </>
                      ) : null}
                    </div>
                  </div>
                </AlertDescription>
              </Alert>
            ) : null}

            <div className="flex flex-wrap items-center gap-3">
              <Button disabled={isResearchOperationRunning} type="submit">
                {isRunningPythonBacktest ? "正在运行..." : "运行 Python 回测"}
              </Button>
              <Button
                disabled={isResearchOperationRunning}
                type="button"
                variant="outline"
                onClick={handleSavePythonStrategy}
              >
                {isSavingPythonStrategy ? "正在保存..." : "保存策略版本"}
              </Button>
              <Button asChild type="button" variant="outline">
                <Link href={researchDataHref}>检查行情数据项</Link>
              </Button>
              <Button
                disabled={isResearchOperationRunning}
                type="button"
                variant="outline"
                onClick={handleScanPythonParameters}
              >
                {isScanningPythonParameters ? "正在扫描..." : "扫描参数"}
              </Button>
              <Button
                disabled={isResearchOperationRunning}
                type="button"
                variant="outline"
                onClick={() => {
                  void handleRunVectorizedScan();
                }}
              >
                {isRunningVectorizedScan
                  ? "正在快速扫描..."
                  : "向量化快速扫描"}
              </Button>
              <Button
                disabled={isResearchOperationRunning}
                type="button"
                variant="outline"
                onClick={handleRunStrategyValidation}
              >
                {isRunningStrategyValidation ? "正在验收..." : "运行滚动验收"}
              </Button>
              <Button
                disabled={isResearchOperationRunning}
                type="button"
                variant="outline"
                onClick={handleLoadVectorizedTemplate}
              >
                载入双路径模板
              </Button>
            </div>
          </form>

          <div className="flex flex-col gap-4">
            <Card className="bg-muted/20 shadow-none">
              <CardContent className="p-4">
                <h4 className="font-semibold text-foreground">数据项导入</h4>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">
                  当前 Python 运行器可直接读取行情、公告情绪等数据项，并以 `wealthquant` 模块暴露行情、因子和下单 API。
                </p>
                <pre className="mt-3 overflow-x-auto rounded-md bg-background p-3 text-xs text-foreground">
                  <code>{pythonDataItemExample}</code>
                </pre>
                <div className="mt-3 flex flex-wrap gap-2">
                  {pythonStrategyDataItems.map((dataItem) => (
                    <Badge key={dataItem} variant="outline">
                      {dataItem}
                    </Badge>
                  ))}
                </div>
                <Button asChild className="mt-3" size="sm" variant="outline">
                  <Link href="/data/items?dataset=llm_announcement_factors">
                    检查 LLM 因子数据项
                  </Link>
                </Button>
              </CardContent>
            </Card>

            {pythonBacktestResult ? (
              <Card className="border-primary/30 bg-primary/5 shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">异步回测结果</h4>
                  <p className="mt-2 text-sm leading-6 text-foreground">
                    {pythonBacktestResult.summary}
                  </p>
                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    <ResearchMetric
                      label="总收益率"
                      value={formatPercent(pythonBacktestResult.metrics.total_return)}
                    />
                    <ResearchMetric
                      label="年化收益"
                      value={formatPercent(pythonBacktestResult.metrics.annualized_return)}
                    />
                    <ResearchMetric
                      label="年化波动"
                      value={formatPercent(pythonBacktestResult.metrics.annualized_volatility)}
                    />
                    <ResearchMetric
                      label="Sharpe"
                      value={metricText(pythonBacktestResult.metrics.sharpe_ratio)}
                    />
                    <ResearchMetric
                      label="最大回撤"
                      value={formatPercent(pythonBacktestResult.metrics.max_drawdown)}
                    />
                    <ResearchMetric
                      label="胜率"
                      value={formatPercent(pythonBacktestResult.metrics.win_rate)}
                    />
                    <ResearchMetric
                      label="盈亏比"
                      value={metricText(pythonBacktestResult.metrics.profit_factor)}
                    />
                    <ResearchMetric
                      label="Calmar"
                      value={metricText(pythonBacktestResult.metrics.calmar_ratio)}
                    />
                    <ResearchMetric
                      label="收益回撤比"
                      value={metricText(pythonBacktestResult.metrics.return_drawdown_ratio)}
                    />
                    <ResearchMetric
                      label="日 VaR 95%"
                      value={formatPercent(pythonBacktestResult.metrics.daily_var_95)}
                    />
                    <ResearchMetric
                      label="日 CVaR 95%"
                      value={formatPercent(pythonBacktestResult.metrics.daily_cvar_95)}
                    />
                    <ResearchMetric
                      label="最大暴露"
                      value={formatPercent(pythonBacktestResult.metrics.max_market_exposure)}
                    />
                    <ResearchMetric
                      label="日均换手"
                      value={formatPercent(pythonBacktestResult.metrics.average_daily_turnover)}
                    />
                    <ResearchMetric
                      label="交易次数"
                      value={metricText(pythonBacktestResult.metrics.trade_count)}
                    />
                    <ResearchMetric
                      label="最终权益"
                      value={metricText(pythonBacktestResult.metrics.final_equity)}
                    />
                    <ResearchMetric
                      label="总手续费"
                      value={metricText(pythonBacktestResult.metrics.total_commission)}
                    />
                    {pythonBacktestResult.metrics.benchmark_symbol !== undefined ? (
                      <>
                        <ResearchMetric
                          label="基准"
                          value={metricText(pythonBacktestResult.metrics.benchmark_symbol)}
                        />
                        <ResearchMetric
                          label="基准收益"
                          value={formatPercent(pythonBacktestResult.metrics.benchmark_return)}
                        />
                        <ResearchMetric
                          label="超额收益"
                          value={formatPercent(pythonBacktestResult.metrics.excess_return)}
                        />
                        <ResearchMetric
                          label="信息比率"
                          value={metricText(pythonBacktestResult.metrics.information_ratio)}
                        />
                        <ResearchMetric
                          label="Beta"
                          value={metricText(pythonBacktestResult.metrics.beta)}
                        />
                      </>
                    ) : null}
                  </div>
                </CardContent>
              </Card>
            ) : (
              <EmptyState title="等待运行 Python 回测">
                编辑策略代码并确认数据项后运行回测，系统会返回收益、回撤、交易次数和 `record` 记录。
              </EmptyState>
            )}
            {pythonBacktestResult?.equity.length ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">
                    收益、回撤、暴露与交易点位
                  </h4>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    累计收益与正式基准使用同一交易日轴；下方同步展示水下回撤和市场暴露，
                    买卖点直接叠加在收益曲线上，便于定位绩效来源。
                  </p>
                  <div className="mt-4">
                    <ResearchEquityChart result={pythonBacktestResult} />
                  </div>
                  <div className="mt-5 border-t border-border pt-5">
                    <h5 className="text-sm font-semibold text-foreground">
                      月度收益热力图
                    </h5>
                    <p className="mt-1 text-xs leading-5 text-muted-foreground">
                      按日收益几何链接，检查收益是否过度集中在少数月份。
                    </p>
                    <div className="mt-3">
                      <ResearchMonthlyHeatmap result={pythonBacktestResult} />
                    </div>
                  </div>
                </CardContent>
              </Card>
            ) : null}
            {pythonBacktestResult ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">数据依赖核验</h4>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    回测运行后记录依赖数据项的覆盖情况，缺失项需要先补齐再进入策略复核。
                  </p>
                  {dataDependencySyncMessage ? (
                    <Alert className="mt-4 border-success/30 bg-success/5 text-success">
                      <AlertDescription>
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                          <span>{dataDependencySyncMessage}</span>
                          <Button
                            className="shrink-0"
                            disabled={isResearchOperationRunning}
                            size="sm"
                            type="button"
                            variant="outline"
                            onClick={() => {
                              void runPythonBacktest();
                            }}
                          >
                            {isRunningPythonBacktest ? "正在运行..." : "重新运行回测"}
                          </Button>
                        </div>
                      </AlertDescription>
                    </Alert>
                  ) : null}
                  {dataDependencySyncError ? (
                    <Alert className="mt-4 border-danger/25 text-danger">
                      <AlertDescription>{dataDependencySyncError}</AlertDescription>
                    </Alert>
                  ) : null}
                  <Table className="mt-4">
                    <TableHeader>
                      <TableRow>
                        <TableHead>数据项</TableHead>
                        <TableHead>状态</TableHead>
                        <TableHead>记录数</TableHead>
                        <TableHead>最近观测</TableHead>
                        <TableHead>操作</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {pythonBacktestResult.data_dependencies.map((dependency) => (
                        <TableRow key={dependency.data_item_code}>
                          <TableCell className="font-mono text-xs">
                            {dependency.data_item_code}
                          </TableCell>
                          <TableCell>
                            <Badge
                              variant={dependency.status === "ready" ? "default" : "destructive"}
                            >
                              {dataDependencyStatusText(dependency.status)}
                            </Badge>
                          </TableCell>
                          <TableCell>{dependency.record_count}</TableCell>
                          <TableCell>{dependency.latest_observed_at ?? "-"}</TableCell>
                          <TableCell>
                            {dependency.status === "ready" ? (
                              <span className="text-xs text-muted-foreground">
                                {dependency.message}
                              </span>
                            ) : dependency.data_item_code === "cn_a_daily_bars" ? (
                              <Button
                                disabled={isResearchOperationRunning}
                                size="sm"
                                type="button"
                                variant="outline"
                                onClick={handleSyncDailyBarsDependency}
                              >
                                {syncingDataItemCode === dependency.data_item_code
                                  ? "正在同步..."
                                  : dataDependencyActionText(dependency.data_item_code)}
                              </Button>
                            ) : (
                              <Button asChild size="sm" variant="outline">
                                <Link href={dataItemHref(dependency.data_item_code)}>
                                  {dataDependencyActionText(dependency.data_item_code)}
                                </Link>
                              </Button>
                            )}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
            ) : null}
            {pythonBacktestResult ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <h4 className="font-semibold text-foreground">交易明细</h4>
                      <p className="mt-2 text-sm leading-6 text-muted-foreground">
                        展示 Python 策略实际触发的买卖指令，便于复核调仓时点、数量和触发原因。
                      </p>
                    </div>
                    <Badge variant="outline">{pythonBacktestResult.trades.length} 笔交易</Badge>
                  </div>
                  {pythonBacktestResult.trades.length > 0 ? (
                    <Table className="mt-4">
                      <TableHeader>
                        <TableRow>
                          <TableHead>日期</TableHead>
                          <TableHead>方向</TableHead>
                          <TableHead>标的</TableHead>
                          <TableHead>价格</TableHead>
                          <TableHead>数量</TableHead>
                          <TableHead>成交金额</TableHead>
                          <TableHead>手续费</TableHead>
                          <TableHead>滑点 bps</TableHead>
                          <TableHead>原因</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {pythonBacktestResult.trades.map((trade) => (
                          <TableRow
                            key={`${trade.trade_date}-${trade.symbol}-${trade.side}-${trade.quantity}-${trade.reason}`}
                          >
                            <TableCell>{trade.trade_date}</TableCell>
                            <TableCell>{tradeSideText(trade.side)}</TableCell>
                            <TableCell className="font-mono text-xs">{trade.symbol}</TableCell>
                            <TableCell>{metricText(trade.price)}</TableCell>
                            <TableCell>{trade.quantity}</TableCell>
                            <TableCell>{metricText(trade.gross_amount)}</TableCell>
                            <TableCell>{metricText(trade.commission)}</TableCell>
                            <TableCell>{metricText(trade.slippage_bps)}</TableCell>
                            <TableCell className="font-mono text-xs">{trade.reason}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  ) : (
                    <EmptyState title="暂无交易明细">
                      本次回测没有触发买卖指令。请检查信号阈值、目标权重和行情覆盖，再决定是否调整参数。
                    </EmptyState>
                  )}
                </CardContent>
              </Card>
            ) : null}
            {pythonBacktestResult ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">策略记录</h4>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    汇总 `record()` 输出的因子、阈值和调试值，用于解释策略为什么触发或跳过交易。
                  </p>
                  {pythonBacktestResult.records.length > 0 ? (
                    <Table className="mt-4">
                      <TableHeader>
                        <TableRow>
                          <TableHead>日期</TableHead>
                          <TableHead>记录值</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {pythonBacktestResult.records.map((record) => (
                          <TableRow
                            key={`${record.trade_date}-${formatRecordValues(record.values)}`}
                          >
                            <TableCell>{record.trade_date}</TableCell>
                            <TableCell className="font-mono text-xs">
                              {formatRecordValues(record.values)}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  ) : (
                    <EmptyState title="暂无策略记录">
                      策略尚未调用 `record()`。建议记录核心因子、阈值和仓位信号，方便复核回测证据。
                    </EmptyState>
                  )}
                </CardContent>
              </Card>
            ) : null}
            {pythonParameterScanResult ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <h4 className="font-semibold text-foreground">参数扫描结果</h4>
                      <p className="mt-2 text-sm leading-6 text-muted-foreground">
                        {pythonParameterScanResult.summary}
                      </p>
                    </div>
                    <Badge variant="outline">
                      {pythonParameterScanResult.candidate_count} 组候选
                    </Badge>
                  </div>
                  <div className="mt-3 rounded-md border border-border bg-muted/20 p-3 text-sm">
                    <p className="font-medium text-foreground">最优参数</p>
                    <p className="mt-1 font-mono text-xs leading-5 text-muted-foreground">
                      {formatParameterSummary(pythonParameterScanResult.best_parameters)}
                    </p>
                  </div>
                  <div className="mt-4">
                    <ResearchParameterChart
                      candidates={pythonParameterScanResult.results.map(
                        (candidate) => ({
                          rank: candidate.rank,
                          parameters: candidate.parameters,
                          metric: numericChartMetric(candidate.metrics.total_return),
                        }),
                      )}
                      metricLabel="总收益率"
                    />
                  </div>
                  <Table className="mt-4">
                    <TableHeader>
                      <TableRow>
                        <TableHead>排名</TableHead>
                        <TableHead>参数</TableHead>
                        <TableHead>总收益率</TableHead>
                        <TableHead>Sharpe</TableHead>
                        <TableHead>最大回撤</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {pythonParameterScanResult.results.map((candidate) => (
                        <TableRow key={`${candidate.rank}-${formatParameterSummary(candidate.parameters)}`}>
                          <TableCell className="font-medium">Rank {candidate.rank}</TableCell>
                          <TableCell className="font-mono text-xs">
                            {formatParameterSummary(candidate.parameters)}
                          </TableCell>
                          <TableCell>{formatPercent(candidate.metrics.total_return)}</TableCell>
                          <TableCell>{metricText(candidate.metrics.sharpe_ratio)}</TableCell>
                          <TableCell>{formatPercent(candidate.metrics.max_drawdown)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
            ) : null}
            {pythonVectorizedScanResult ? (
              <Card
                className={
                  pythonVectorizedScanResult.contract_status === "passed"
                    ? "border-success/30 bg-success/5 shadow-none"
                    : "border-danger/25 bg-danger/5 shadow-none"
                }
              >
                <CardContent className="flex flex-col gap-4 p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <h4 className="font-semibold text-foreground">
                        纯目标权重快速扫描
                      </h4>
                      <p className="mt-1 text-sm leading-6 text-muted-foreground">
                        {pythonVectorizedScanResult.summary}
                      </p>
                    </div>
                    <StatusPill
                      tone={
                        pythonVectorizedScanResult.contract_status === "passed"
                          ? "ok"
                          : "failed"
                      }
                    >
                      {pythonVectorizedScanResult.contract_status === "passed"
                        ? "双路径契约通过"
                        : "双路径契约阻断"}
                    </StatusPill>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    <ResearchMetric
                      label="快速筛选 / 精确复排"
                      value={`${pythonVectorizedScanResult.candidate_count} / ${pythonVectorizedScanResult.exact_candidate_count}`}
                    />
                    <ResearchMetric
                      label="逐日前缀审计"
                      value={`${pythonVectorizedScanResult.point_in_time_audit.audited_date_count} / ${pythonVectorizedScanResult.point_in_time_audit.total_date_count}`}
                    />
                    <ResearchMetric
                      label="目标权重对账"
                      value={`${pythonVectorizedScanResult.signal_comparison.matched_signal_count} / ${pythonVectorizedScanResult.signal_comparison.expected_signal_count}`}
                    />
                    <ResearchMetric
                      label="规范订单重放"
                      value={`${pythonVectorizedScanResult.order_replay.candidate_order_count} / ${pythonVectorizedScanResult.order_replay.event_trade_count}`}
                    />
                  </div>

                  <div className="grid gap-3 sm:grid-cols-3">
                    <Card className="bg-background shadow-none">
                      <CardContent className="flex items-center justify-between gap-3 p-3">
                        <span className="text-sm text-muted-foreground">
                          前视偏差审计
                        </span>
                        <StatusPill
                          tone={
                            pythonVectorizedScanResult.point_in_time_audit
                              .status === "passed"
                              ? "ok"
                              : "failed"
                          }
                        >
                          {pythonVectorizedScanResult.point_in_time_audit.status ===
                          "passed"
                            ? "通过"
                            : "阻断"}
                        </StatusPill>
                      </CardContent>
                    </Card>
                    <Card className="bg-background shadow-none">
                      <CardContent className="flex items-center justify-between gap-3 p-3">
                        <span className="text-sm text-muted-foreground">
                          事件信号对账
                        </span>
                        <StatusPill
                          tone={
                            pythonVectorizedScanResult.signal_comparison.status ===
                            "passed"
                              ? "ok"
                              : "failed"
                          }
                        >
                          {pythonVectorizedScanResult.signal_comparison.status ===
                          "passed"
                            ? "通过"
                            : "阻断"}
                        </StatusPill>
                      </CardContent>
                    </Card>
                    <Card className="bg-background shadow-none">
                      <CardContent className="flex items-center justify-between gap-3 p-3">
                        <span className="text-sm text-muted-foreground">
                          订单与估值重放
                        </span>
                        <StatusPill
                          tone={
                            pythonVectorizedScanResult.order_replay.status ===
                            "passed"
                              ? "ok"
                              : "failed"
                          }
                        >
                          {pythonVectorizedScanResult.order_replay.status ===
                          "passed"
                            ? "通过"
                            : "阻断"}
                        </StatusPill>
                      </CardContent>
                    </Card>
                  </div>

                  <div>
                    <p className="text-sm font-medium text-foreground">
                      事件引擎最优参数
                    </p>
                    <p className="mt-1 font-mono text-xs leading-5 text-muted-foreground">
                      {formatParameterSummary(
                        pythonVectorizedScanResult.best_parameters,
                      )}
                    </p>
                  </div>
                  <ResearchParameterChart
                    candidates={pythonVectorizedScanResult.results.map(
                      (candidate) => ({
                        rank: candidate.exact_rank ?? candidate.fast_rank,
                        parameters: candidate.parameters,
                        metric: numericChartMetric(
                          candidate.event_metrics?.total_return ??
                            candidate.vector_metrics.total_return,
                        ),
                      }),
                    )}
                    metricLabel="精确收益率"
                  />

                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>快速排名</TableHead>
                        <TableHead>精确排名</TableHead>
                        <TableHead>参数</TableHead>
                        <TableHead>近似收益</TableHead>
                        <TableHead>精确收益</TableHead>
                        <TableHead>信号对账</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {pythonVectorizedScanResult.results.map((candidate) => (
                        <TableRow
                          key={`${candidate.fast_rank}-${formatParameterSummary(candidate.parameters)}`}
                        >
                          <TableCell>#{candidate.fast_rank}</TableCell>
                          <TableCell>
                            {candidate.exact_rank
                              ? `#${candidate.exact_rank}`
                              : "未复排"}
                          </TableCell>
                          <TableCell className="font-mono text-xs">
                            {formatParameterSummary(candidate.parameters)}
                          </TableCell>
                          <TableCell>
                            {formatPercent(candidate.vector_metrics.total_return)}
                          </TableCell>
                          <TableCell>
                            {candidate.event_metrics
                              ? formatPercent(candidate.event_metrics.total_return)
                              : "-"}
                          </TableCell>
                          <TableCell>
                            {candidate.signal_comparison ? (
                              <StatusPill
                                tone={
                                  candidate.signal_comparison.status === "passed"
                                    ? "ok"
                                    : "failed"
                                }
                              >
                                {candidate.signal_comparison.status === "passed"
                                  ? "通过"
                                  : "阻断"}
                              </StatusPill>
                            ) : (
                              <Badge variant="outline">未复排</Badge>
                            )}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>

                  {pythonVectorizedScanResult.findings.some(
                    (finding) => finding.severity === "blocking",
                  ) ? (
                    <Alert variant="destructive">
                      <AlertDescription>
                        <ul className="grid list-disc gap-1 pl-5 text-sm">
                          {pythonVectorizedScanResult.findings
                            .filter(
                              (finding) => finding.severity === "blocking",
                            )
                            .map((finding) => (
                              <li key={finding.code}>{finding.message}</li>
                            ))}
                        </ul>
                      </AlertDescription>
                    </Alert>
                  ) : (
                    <Alert>
                      <AlertDescription>
                        双路径一致性已经通过，但全样本快速扫描不具备晋级资格。
                        下一步请使用“运行滚动验收”生成样本外证据。
                      </AlertDescription>
                    </Alert>
                  )}
                  <p className="text-xs leading-5 text-muted-foreground">
                    {pythonVectorizedScanResult.disclosure}
                  </p>
                </CardContent>
              </Card>
            ) : null}
            {pythonStrategyValidationResult ? (
              <Card
                className={
                  pythonStrategyValidationResult.acceptance_status === "ready"
                    ? "border-success/30 bg-success/5 shadow-none"
                    : "border-danger/25 bg-danger/5 shadow-none"
                }
              >
                <CardContent className="flex flex-col gap-4 p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <h4 className="font-semibold text-foreground">
                        样本外滚动验收
                      </h4>
                      <p className="mt-2 text-sm leading-6 text-muted-foreground">
                        {pythonStrategyValidationResult.summary}
                      </p>
                    </div>
                    <StatusPill
                      tone={
                        pythonStrategyValidationResult.acceptance_status === "ready"
                          ? "ok"
                          : "failed"
                      }
                    >
                      {pythonStrategyValidationResult.acceptance_status === "ready"
                        ? "验收通过"
                        : "验收阻断"}
                    </StatusPill>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <ResearchMetric
                      label="样本外窗口"
                      value={`${pythonStrategyValidationResult.fold_count} / ${pythonStrategyValidationResult.minimum_folds}`}
                    />
                    <ResearchMetric
                      label="样本外收益"
                      value={formatPercent(
                        pythonStrategyValidationResult.aggregate_metrics.total_return ??
                          undefined,
                      )}
                    />
                    <ResearchMetric
                      label="样本外超额"
                      value={formatPercent(
                        pythonStrategyValidationResult.aggregate_metrics.excess_return ??
                          undefined,
                      )}
                    />
                    <ResearchMetric
                      label="样本外最大回撤"
                      value={formatPercent(
                        pythonStrategyValidationResult.aggregate_metrics.max_drawdown ??
                          undefined,
                      )}
                    />
                    <ResearchMetric
                      label="样本外 Sharpe"
                      value={metricText(
                        pythonStrategyValidationResult.aggregate_metrics.sharpe_ratio ??
                          undefined,
                      )}
                    />
                    <ResearchMetric
                      label="样本外交易"
                      value={metricText(
                        pythonStrategyValidationResult.aggregate_metrics.trade_count ??
                          undefined,
                      )}
                    />
                    <ResearchMetric
                      label="参数稳定度"
                      value={formatPercent(
                        pythonStrategyValidationResult.parameter_stability.score,
                      )}
                    />
                    <ResearchMetric
                      label="正式基准"
                      value={metricText(
                        pythonStrategyValidationResult.aggregate_metrics
                          .benchmark_symbol ?? undefined,
                      )}
                    />
                  </div>
                  <ResearchValidationChart
                    result={pythonStrategyValidationResult}
                  />
                  <div className="flex flex-col gap-3">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                      <div>
                        <h5 className="text-sm font-semibold text-foreground">
                          双引擎一致性
                        </h5>
                        <p className="mt-1 text-xs leading-5 text-muted-foreground">
                          {pythonStrategyValidationResult.engine_comparison.canonical_engine}
                          {" → "}
                          {pythonStrategyValidationResult.engine_comparison.candidate_engine}
                          {" · vectorbt "}
                          {pythonStrategyValidationResult.engine_comparison.candidate_version}
                        </p>
                      </div>
                      <StatusPill
                        tone={
                          pythonStrategyValidationResult.engine_comparison.status ===
                          "passed"
                            ? "ok"
                            : "failed"
                        }
                      >
                        {pythonStrategyValidationResult.engine_comparison.status ===
                        "passed"
                          ? "一致性通过"
                          : "一致性阻断"}
                      </StatusPill>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <ResearchMetric
                        label="通过窗口"
                        value={`${pythonStrategyValidationResult.engine_comparison.passed_fold_count} / ${pythonStrategyValidationResult.engine_comparison.fold_count}`}
                      />
                      <ResearchMetric
                        label="订单核对"
                        value={`${pythonStrategyValidationResult.engine_comparison.candidate_order_count} / ${pythonStrategyValidationResult.engine_comparison.event_trade_count}`}
                      />
                      <ResearchMetric
                        label="最大收益差"
                        value={`${metricText(
                          pythonStrategyValidationResult.engine_comparison
                            .maximum_differences.total_return_bps,
                        )} bps`}
                      />
                      <ResearchMetric
                        label="最大日权益差"
                        value={formatPercent(
                          pythonStrategyValidationResult.engine_comparison
                            .maximum_differences.maximum_daily_equity_relative,
                        )}
                      />
                    </div>
                    {pythonStrategyValidationResult.engine_comparison
                      .unsupported_reasons.length > 0 ? (
                      <Alert variant="destructive">
                        <AlertDescription>
                          <ul className="grid list-disc gap-1 pl-5 text-sm">
                            {pythonStrategyValidationResult.engine_comparison.unsupported_reasons.map(
                              (reason) => (
                                <li key={reason}>{reason}</li>
                              ),
                            )}
                          </ul>
                        </AlertDescription>
                      </Alert>
                    ) : null}
                    <p className="text-xs leading-5 text-muted-foreground">
                      {pythonStrategyValidationResult.engine_comparison.disclosure}
                    </p>
                  </div>
                  <div>
                    <h5 className="text-sm font-semibold text-foreground">
                      成本压力
                    </h5>
                    <Table className="mt-2">
                      <TableHeader>
                        <TableRow>
                          <TableHead>成本倍数</TableHead>
                          <TableHead>样本外收益</TableHead>
                          <TableHead>Sharpe</TableHead>
                          <TableHead>最大回撤</TableHead>
                          <TableHead>费用</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {pythonStrategyValidationResult.cost_stress.map((stress) => (
                          <TableRow key={stress.label}>
                            <TableCell className="font-medium">
                              {stress.label}
                            </TableCell>
                            <TableCell>
                              {formatPercent(
                                stress.metrics.total_return ?? undefined,
                              )}
                            </TableCell>
                            <TableCell>
                              {metricText(
                                stress.metrics.sharpe_ratio ?? undefined,
                              )}
                            </TableCell>
                            <TableCell>
                              {formatPercent(
                                stress.metrics.max_drawdown ?? undefined,
                              )}
                            </TableCell>
                            <TableCell>
                              {metricText(
                                stress.metrics.total_commission ?? undefined,
                              )}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                  <div>
                    <h5 className="text-sm font-semibold text-foreground">
                      滚动窗口证据
                    </h5>
                    <Table className="mt-2">
                      <TableHeader>
                        <TableRow>
                          <TableHead>窗口</TableHead>
                          <TableHead>训练区间</TableHead>
                          <TableHead>样本外区间</TableHead>
                          <TableHead>选择参数</TableHead>
                          <TableHead>样本外收益</TableHead>
                          <TableHead>引擎重放</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {pythonStrategyValidationResult.folds.map((fold) => (
                          <TableRow key={fold.fold}>
                            <TableCell>Fold {fold.fold}</TableCell>
                            <TableCell>
                              {fold.training_start} 至 {fold.training_end}
                            </TableCell>
                            <TableCell>
                              {fold.test_start} 至 {fold.test_end}
                            </TableCell>
                            <TableCell className="font-mono text-xs">
                              {formatParameterSummary(fold.selected_parameters)}
                            </TableCell>
                            <TableCell>
                              {formatPercent(fold.test_metrics.total_return)}
                            </TableCell>
                            <TableCell>
                              <StatusPill
                                tone={
                                  fold.engine_comparison.status === "passed"
                                    ? "ok"
                                    : "failed"
                                }
                              >
                                {fold.engine_comparison.status === "passed"
                                  ? "通过"
                                  : "阻断"}
                              </StatusPill>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                  {pythonStrategyValidationResult.findings.some(
                    (finding) => finding.status === "blocked",
                  ) ? (
                    <Alert variant="destructive">
                      <AlertDescription>
                        <ul className="grid list-disc gap-1 pl-5 text-sm">
                          {pythonStrategyValidationResult.findings
                            .filter((finding) => finding.status === "blocked")
                            .map((finding) => (
                              <li key={finding.rule_code}>{finding.message}</li>
                            ))}
                        </ul>
                      </AlertDescription>
                    </Alert>
                  ) : (
                    <div className="grid gap-3">
                      <Alert>
                        <AlertDescription>
                          样本外收益、正式基准、参数稳定性、最高成本压力和
                          vectorbt 订单重放均已通过。只有同一源码的双路径扫描也完成
                          point-in-time、信号与订单三重审计，且两条研究运行均经人工批准，
                          才能晋级为不可变策略版本。
                        </AlertDescription>
                      </Alert>
                      <Field>
                        <FieldLabel htmlFor="strategy-promotion-note">
                          晋级说明
                        </FieldLabel>
                        <Textarea
                          id="strategy-promotion-note"
                          onChange={(event) =>
                            setStrategyPromotionNote(event.target.value)
                          }
                          rows={2}
                          value={strategyPromotionNote}
                        />
                        <FieldDescription>
                          {matchingExplorationRun
                            ? `已匹配双路径扫描 ${matchingExplorationRun.id.slice(0, 8)}。`
                            : "尚未匹配已批准的同源码双路径扫描。"}
                        </FieldDescription>
                      </Field>
                      <Button
                        disabled={
                          isPromotingStrategy ||
                          promotableValidationRun?.review_status !== "approved" ||
                          promotableValidationRun?.quality_status !== "ready" ||
                          !matchingExplorationRun
                        }
                        onClick={handlePromoteStrategyVersion}
                        type="button"
                      >
                        {isPromotingStrategy
                          ? "正在晋级..."
                          : "晋级为不可变策略版本"}
                      </Button>
                    </div>
                  )}
                  <p className="text-xs leading-5 text-muted-foreground">
                    每个 Fold 在训练窗口内独立选参，样本外组合从初始资金重新开始；
                    汇总收益按各样本外日收益几何链接。系统不会把全样本最优参数或重叠训练收益计入样本外绩效。
                  </p>
                </CardContent>
              </Card>
            ) : null}
            {savedPythonStrategy?.current_version ? (
              <Card className="border-success/30 bg-success/5 shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">
                    已保存策略版本：{savedPythonStrategy.code}@{savedPythonStrategy.current_version.version}
                  </h4>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    运行器 {savedPythonStrategy.current_version.runtime}
                  </p>
                </CardContent>
              </Card>
            ) : null}
            {strategyPromotion ? (
              <Card className="border-success/30 bg-success/5 shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">
                    策略版本已完成正式晋级
                  </h4>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    晋级证据 {strategyPromotion.id.slice(0, 8)} · 策略版本{" "}
                    {strategyPromotion.strategy_version_id.slice(0, 8)} · 政策{" "}
                    {strategyPromotion.policy_version}
                  </p>
                  <p className="mt-1 text-xs leading-5 text-muted-foreground">
                    任一关联研究运行被重新打开或驳回时，晋级会自动撤销；
                    production 准入与每次提交都会重新核验。
                  </p>
                </CardContent>
              </Card>
            ) : null}
          </div>
        </div>
      </ResearchSection>

      <ResearchSection
        description="按时间统一查看正式研究与旧引擎回测；正式运行保留质量、复核和复现证据，旧记录明确标注只读语义。"
        title="统一研究历史"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>运行</TableHead>
              <TableHead>质量与复核</TableHead>
              <TableHead>核心指标</TableHead>
              <TableHead>复现证据</TableHead>
              <TableHead>操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {researchHistory.map((run) => {
              const formalRun = researchRuns.find(
                (researchItem) =>
                  run.source_type === "formal" && researchItem.id === run.id,
              );
              const manifestArtifact = formalRun?.artifacts.find(
                (artifact) => artifact.kind === "dataset_manifest",
              );
              const executionLogArtifact = formalRun?.artifacts.find(
                (artifact) => artifact.kind === "execution_log",
              );
              return (
              <TableRow key={run.id}>
                <TableCell>
                  <div className="font-medium text-foreground">{run.name}</div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    {researchRunTypeText(run.run_type)} · {run.market} ·{" "}
                    {run.start_date} 至 {run.end_date}
                  </div>
                </TableCell>
                <TableCell>
                  <div className="flex flex-col items-start gap-2">
                    <StatusPill tone={researchQualityStatusTone(run.quality_status)}>
                      {researchQualityStatusText(run.quality_status)}
                    </StatusPill>
                    <span className="text-xs text-muted-foreground">
                      {run.quality_policy_version
                        ? `门禁 ${run.quality_policy_version} · `
                        : ""}
                      {run.review_status
                        ? researchReviewStatusText(run.review_status)
                        : run.is_shared_legacy
                          ? "迁移前公共只读记录"
                          : "当前账户旧引擎记录"}
                      {formalRun?.review_note ? ` · ${formalRun.review_note}` : ""}
                    </span>
                    {run.quality_status !== "ready" ? (
                      <span
                        className={
                          run.quality_status === "blocked"
                            ? "text-xs text-danger"
                            : run.quality_status === "review"
                              ? "text-xs text-warning"
                              : "text-xs text-muted-foreground"
                        }
                      >
                        {formalRun
                          ? researchQualityFindingSummary(
                              formalRun.quality_findings,
                            ) || "等待重新运行质量检查"
                          : "旧引擎未执行正式质量门禁"}
                      </span>
                    ) : null}
                  </div>
                </TableCell>
                <TableCell>
                  {run.run_type === "qlib_workflow" ? (
                    <div className="flex flex-col gap-1">
                      <span>
                        IC {metricText(researchHistoryMetricValue(run, "test_ic_mean"))}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        Rank IC{" "}
                        {metricText(
                          researchHistoryMetricValue(run, "test_rank_ic_mean"),
                        )}{" "}
                        · 预测{" "}
                        {metricText(
                          researchHistoryMetricValue(run, "prediction_count"),
                        )}
                      </span>
                    </div>
                  ) : (
                    <div className="flex flex-col gap-1">
                      <span>
                        收益{" "}
                        {formatPercent(
                          researchHistoryMetricValue(run, "total_return"),
                        )}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        最大回撤{" "}
                        {formatPercent(
                          researchHistoryMetricValue(run, "max_drawdown"),
                        )}{" "}
                        · Sharpe{" "}
                        {metricText(
                          researchHistoryMetricValue(run, "sharpe_ratio"),
                        )}
                      </span>
                    </div>
                  )}
                </TableCell>
                <TableCell>
                  <div className="flex flex-col gap-1 text-xs text-muted-foreground">
                    <span>运行 {run.id.slice(0, 8)}</span>
                    <span>
                      {run.environment_hash
                        ? `环境 ${run.environment_hash.slice(0, 8)}`
                        : `引擎 ${run.engine}`}
                    </span>
                    <span>{run.artifact_count} 个制品</span>
                    {manifestArtifact || executionLogArtifact ? (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {manifestArtifact ? (
                          <Button
                            aria-label={`查看 ${run.name} 快照清单`}
                            size="sm"
                            type="button"
                            variant="ghost"
                            onClick={() =>
                              handlePreviewArtifact(
                                manifestArtifact,
                                `${run.name} · 快照清单`,
                              )
                            }
                          >
                            快照清单
                          </Button>
                        ) : null}
                        {executionLogArtifact ? (
                          <Button
                            aria-label={`查看 ${run.name} 执行日志`}
                            size="sm"
                            type="button"
                            variant="ghost"
                            onClick={() =>
                              handlePreviewArtifact(
                                executionLogArtifact,
                                `${run.name} · 执行日志`,
                              )
                            }
                          >
                            执行日志
                          </Button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                </TableCell>
                <TableCell>
                  <div className="flex flex-wrap items-center gap-2">
                    {formalRun ? (
                      <>
                        <ResearchRunReviewControls
                          isSubmitting={isReviewing}
                          onSubmit={(status, note) =>
                            submitResearchReview(formalRun, status, note)
                          }
                          researchRun={formalRun}
                          showQuality={false}
                        />
                        <FactorModelPublishControls
                          isSubmitting={isPublishingFactorModel}
                          onSubmit={(payload) =>
                            publishResearchFactorModel(formalRun, payload)
                          }
                          release={factorModelReleases.find(
                            (item) => item.research_run_id === formalRun.id,
                          )}
                          researchRun={formalRun}
                        />
                      </>
                    ) : (
                      <StatusPill tone="neutral">旧引擎只读</StatusPill>
                    )}
                  </div>
                </TableCell>
              </TableRow>
              );
            })}
            {researchHistory.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5}>
                  <EmptyState title="暂无研究历史">
                    完成一次回测或参数扫描后，系统会在这里统一保存运行、质量、复核和制品证据。
                  </EmptyState>
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>

      <ResearchSection
        description="统一呈现策略版本、核心参数和启用状态，作为运行与回测结果的解释基础。"
        title="策略版本"
      >
        <div className="grid gap-4 xl:grid-cols-2">
          {strategies.map((strategy) => (
            <Card className="bg-muted/20 shadow-none" key={strategy.id}>
              <CardContent className="p-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h3 className="text-base font-semibold text-foreground">{strategy.name}</h3>
                    <p className="mt-1 text-sm text-primary">{strategy.code}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <StatusPill
                      tone={strategyLifecycleTone(
                        strategy.current_version?.lifecycle_status,
                      )}
                    >
                      {strategyLifecycleText(
                        strategy.current_version?.lifecycle_status,
                      )}
                    </StatusPill>
                    <StatusPill
                      tone={strategyHealthTone(
                        strategy.current_version?.health_status,
                      )}
                    >
                      {strategyHealthText(
                        strategy.current_version?.health_status,
                      )}
                    </StatusPill>
                  </div>
                </div>
                {strategy.description ? (
                  <p className="mt-3 text-sm leading-6 text-muted-foreground">
                    {strategy.description}
                  </p>
                ) : null}
                <EvidenceList
                  className="mt-4 border-0 bg-transparent p-0"
                  emptyTitle="暂无策略参数"
                  gridClassName="sm:grid-cols-3"
                  itemClassName="border-0 bg-muted/20"
                  items={strategyEvidenceItems(strategy)}
                />
                {strategy.current_version?.language === "python" ? (
                  <StrategyLifecycleControls
                    accessToken={accessToken}
                    onStrategiesChanged={onStrategiesChanged}
                    strategy={strategy}
                  />
                ) : null}
              </CardContent>
            </Card>
          ))}
          {strategies.length === 0 ? (
            <EmptyState title="尚未配置策略"
              action={
                <EmptyActionGroup label="策略配置恢复路径">
                  <Button asChild size="sm">
                    <Link href={researchDataHref}>配置研究数据</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/market-rules">查看市场规则</Link>
                  </Button>
                </EmptyActionGroup>
            }
          >
              尚未配置策略。先配置研究数据、市场规则和策略版本，再运行验证形成信号依据。
            </EmptyState>
          ) : null}
        </div>
      </ResearchSection>

      <div className="grid gap-6 xl:grid-cols-2">
        <ResearchSection title="运行记录">
          <div className="flex flex-col gap-3">
            {runs.map((run) => (
              <Card className="shadow-none" key={run.id}>
                <CardContent className="p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <p className="font-medium text-foreground">{run.strategy_code}</p>
                      <p className="mt-1 text-sm text-muted-foreground">
                        {run.strategy_version} / {runTypeText(run.run_type)} /{" "}
                        {formatDateTime(run.started_at)}
                      </p>
                    </div>
                    <StatusPill tone={run.status === "completed" ? "ok" : "neutral"}>
                      {runStatusText(run.status)}
                    </StatusPill>
                  </div>
                  {run.message ? <p className="mt-3 text-sm text-foreground">{run.message}</p> : null}
                </CardContent>
              </Card>
            ))}
            {runs.length === 0 ? (
              <EmptyState title="暂无策略运行记录"
                action={
                  <EmptyActionGroup label="策略运行恢复路径">
                    <Button asChild size="sm" variant="outline">
                      <Link href="/research/strategy-validation">查看策略验证</Link>
                    </Button>
                    <Button asChild size="sm" variant="outline">
                      <Link href={researchDataHref}>配置研究数据</Link>
                    </Button>
                  </EmptyActionGroup>
                }
              >
                暂无策略运行记录。先确认策略版本和数据窗口，再触发运行，生成可复查的信号来源。
              </EmptyState>
            ) : null}
          </div>
        </ResearchSection>
      </div>

      <ResearchSection
        description="通过收益、回撤和交易次数校验策略稳定性，作为信号进入交易前的验证依据。"
        title="回测验证"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>回测</TableHead>
              <TableHead>标的</TableHead>
              <TableHead>指标</TableHead>
              <TableHead>后续处理</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {visibleBacktests.map((run) => (
              <TableRow key={run.id}>
                <TableCell>
                  <div className="font-medium text-foreground">{run.name}</div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    {run.start_date} 至 {run.end_date}
                  </div>
                </TableCell>
                <TableCell>
                  {run.market} / {symbolsText(run)}
                </TableCell>
                <TableCell>
                  <div className="flex flex-col gap-1">
                    <span>总收益率 {formatPercent(run.report?.metrics.total_return)}</span>
                    <span className="text-muted-foreground">
                      最大回撤 {formatPercent(run.report?.metrics.max_drawdown)} / 交易数{" "}
                      {metricText(run.report?.metrics.trade_count)}
                    </span>
                  </div>
                </TableCell>
                <TableCell>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/strategy-validation">查看验证</Link>
                  </Button>
                </TableCell>
              </TableRow>
            ))}
            {visibleBacktests.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4}>
                  <EmptyState title="暂无策略回测记录"
                    action={
                      <EmptyActionGroup label="策略回测恢复路径">
                        <Button asChild size="sm">
                          <Link href="/research/strategy-validation">查看策略验证</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href={researchDataHref}>配置研究数据</Link>
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    暂无策略回测记录。先补齐行情和市场规则，再通过收益、回撤和交易次数判断策略是否值得进入信号队列。
                  </EmptyState>
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>

      <Dialog
        open={artifactPreview !== null}
        onOpenChange={(open) => {
          if (!open && !artifactPreview?.loading) {
            setArtifactPreview(null);
          }
        }}
      >
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>{artifactPreview?.title ?? "研究制品"}</DialogTitle>
            <DialogDescription>
              已校验 ETag 与制品元数据；内容来自当前正式研究运行的权威对象存储。
            </DialogDescription>
          </DialogHeader>
          {artifactPreview?.loading ? (
            <p className="text-sm text-muted-foreground">正在读取并校验制品...</p>
          ) : null}
          {artifactPreview?.error ? (
            <Alert variant="destructive">
              <AlertDescription>{artifactPreview.error}</AlertDescription>
            </Alert>
          ) : null}
          {artifactPreview && !artifactPreview.loading && !artifactPreview.error ? (
            <pre className="max-h-[60vh] overflow-auto rounded-md bg-muted p-4 text-xs leading-5 text-foreground">
              <code>{formatArtifactPreview(artifactPreview.content)}</code>
            </pre>
          ) : null}
          <DialogFooter>
            <Button
              disabled={artifactPreview?.loading}
              type="button"
              variant="outline"
              onClick={() => setArtifactPreview(null)}
            >
              关闭
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function defaultPythonStrategyCode(symbol: string) {
  const targetSymbol = symbol || "600000.SS";
  return [
    (
      "from wealthquant import attribute_history, get_current_data, " +
      "llm_factor, order_target_value, parameter, record, run_monthly, run_weekly, " +
      "set_benchmark, set_commission, set_slippage"
    ),
    "",
    "def initialize(context):",
    "    set_benchmark(\"000300.SH\")",
    "    set_commission(commission_bps=2.5, min_fee=5)",
    "    set_slippage(slippage_bps=5)",
    "    run_weekly(rebalance, weekday=1, time=\"open\")",
    "    run_monthly(monthly_audit, monthday=1, time=\"close\")",
    "",
    "def before_trading_start(context):",
    "    record(trade_day=str(context.current_date))",
    "",
    "def rebalance(context):",
    "    lookback = int(parameter(\"lookback\", 2))",
    "    target_weight = float(parameter(\"target_weight\", 1.0))",
    "    target_value = float(parameter(\"target_value\", 100000)) * target_weight",
    `    bars = attribute_history("${targetSymbol}", lookback, fields=["close", "volume"])`,
    "    current = get_current_data()",
    `    quote = current["${targetSymbol}"]`,
    `    sentiment = float(llm_factor("${targetSymbol}", "sentiment_score", default=0))`,
    `    risk_score = float(llm_factor("${targetSymbol}", "risk_score", default=1))`,
    "    record(",
    "        history_count=len(bars),",
    "        target_value=target_value,",
    "        last_price=quote.last_price,",
    "        paused=quote.paused,",
    "        llm_sentiment=sentiment,",
    "        llm_risk=risk_score,",
    "        volume_sum=int(bars[\"volume\"].sum()) if len(bars) else 0,",
    "    )",
    "    if len(bars) < lookback:",
    "        return",
    "    if bars[\"close\"].iloc[-1] > bars[\"close\"].iloc[0] and sentiment > 0 and risk_score < 0.7:",
    `        order_target_value("${targetSymbol}", target_value)`,
    "    else:",
    `        order_target_value("${targetSymbol}", 0.0)`,
    "",
    "def after_trading_end(context):",
    "    record(final_equity=context.portfolio.total_value)",
    "",
    "def monthly_audit(context):",
    "    record(monthly_equity=context.portfolio.total_value)",
  ].join("\n");
}

function vectorizedTargetWeightStrategyCode(symbol: string) {
  const targetSymbol = symbol || "600000.SS";
  return [
    "import pandas as pd",
    (
      "from wealthquant import history, order_target_percent, parameter, " +
      "record, run_weekly, set_benchmark, set_commission, set_slippage"
    ),
    "",
    `SYMBOL = "${targetSymbol}"`,
    "",
    "def initialize(context):",
    '    set_benchmark("000300.SH")',
    "    set_commission(commission_bps=2.5, min_fee=5)",
    "    set_slippage(slippage_bps=5)",
    '    run_weekly(rebalance, weekday=1, time="close")',
    "",
    "def rebalance(context):",
    '    slow_window = int(parameter("slow_window", 60))',
    '    target_weight = float(parameter("target_weight", 0.8))',
    '    closes = history(SYMBOL, slow_window, "close")',
    "    if len(closes) < slow_window:",
    "        return",
    "    moving_average = sum(closes) / len(closes)",
    "    weight = target_weight if closes[-1] > moving_average else 0.0",
    '    order_target_percent(SYMBOL, weight, reason="weekly_trend_target")',
    "    record(",
    "        close=closes[-1],",
    "        moving_average=moving_average,",
    "        target_weight=weight,",
    "    )",
    "",
    "def handle_data(context, data):",
    "    pass",
    "",
    "def build_target_weights(data, parameters):",
    "    slow_window = int(parameters.get(\"slow_window\", 60))",
    "    target_weight = float(parameters.get(\"target_weight\", 0.8))",
    "    close = data[SYMBOL][\"close\"]",
    "    moving_average = close.rolling(",
    "        slow_window, min_periods=slow_window",
    "    ).mean()",
    "    week_key = pd.Series(",
    "        close.index.to_period(\"W\").astype(str), index=close.index",
    "    )",
    "    rebalance_dates = close.index[",
    "        week_key.ne(week_key.shift(1)) & moving_average.notna()",
    "    ]",
    "    weights = pd.DataFrame(",
    "        index=close.index, columns=list(data), dtype=float",
    "    )",
    "    weights.loc[rebalance_dates, SYMBOL] = (",
    "        close.loc[rebalance_dates] > moving_average.loc[rebalance_dates]",
    "    ).astype(float) * target_weight",
    "    return weights",
  ].join("\n");
}

const pythonDataItemExample = [
  "import numpy as np",
  "import pandas as pd",
  "from wealthquant import history, data_items, llm_factor",
  "",
  'closes = pd.Series(history("600000.SS", 20, "close"))',
  "volatility = float(np.std(closes.to_numpy()))",
  'factors = data_items("llm_announcement_factors", symbol="600000.SS", count=1)',
  'score = llm_factor("600000.SS", "sentiment_score", default=0)',
].join("\n");

function parsePythonStrategyDataItems(sourceText: string) {
  return Array.from(
    new Set(
      sourceText
        .split(/[\n,]/)
        .map((dataItem) => dataItem.trim())
        .filter(Boolean),
    ),
  );
}

function parseSymbolInput(sourceText: string) {
  return sourceText
    .split(",")
    .map((symbol) => symbol.trim())
    .filter(Boolean);
}

function syncMarketCode(marketCode: string) {
  return marketCode.trim() === "CN" ? "CN_A" : marketCode.trim() || "CN_A";
}

function toAshareSyncSymbol(symbol: string) {
  if (symbol.endsWith(".SS")) {
    return `${symbol.slice(0, -3)}.SH`;
  }
  return symbol;
}

type ParseObjectResult =
  | { ok: true; value: Record<string, unknown> }
  | { ok: false; message: string };

type ParseGridResult =
  | { ok: true; value: Record<string, unknown[]> }
  | { ok: false; message: string };

type ValidationConfigurationResult =
  | {
      ok: true;
      value: {
        trainingDays: number;
        testDays: number;
        stepDays: number;
        minimumFolds: number;
      };
    }
  | { ok: false; message: string };

function parseJsonObject(sourceText: string, label: string): ParseObjectResult {
  try {
    const value: unknown = JSON.parse(sourceText);
    if (!isPlainObject(value)) {
      return { ok: false, message: `${label}必须是 JSON 对象。` };
    }
    return { ok: true, value };
  } catch {
    return { ok: false, message: `${label} JSON 格式不正确。` };
  }
}

function parseParameterGrid(sourceText: string): ParseGridResult {
  const parsed = parseJsonObject(sourceText, "参数扫描网格");
  if (!parsed.ok) {
    return parsed;
  }
  const invalidKey = Object.entries(parsed.value).find(
    ([, value]) => !Array.isArray(value) || value.length === 0,
  )?.[0];
  if (invalidKey) {
    return { ok: false, message: `参数扫描网格中的 ${invalidKey} 至少需要一个候选值。` };
  }
  return { ok: true, value: parsed.value as Record<string, unknown[]> };
}

function parseValidationConfiguration(values: {
  trainingDays: string;
  testDays: string;
  stepDays: string;
  minimumFolds: string;
}): ValidationConfigurationResult {
  const parsed = {
    trainingDays: Number(values.trainingDays),
    testDays: Number(values.testDays),
    stepDays: Number(values.stepDays),
    minimumFolds: Number(values.minimumFolds),
  };
  if (
    !Number.isInteger(parsed.trainingDays) ||
    parsed.trainingDays < 60 ||
    !Number.isInteger(parsed.testDays) ||
    parsed.testDays < 20 ||
    !Number.isInteger(parsed.stepDays) ||
    parsed.stepDays < 20 ||
    !Number.isInteger(parsed.minimumFolds) ||
    parsed.minimumFolds < 3
  ) {
    return {
      ok: false,
      message:
        "滚动验收至少需要 60 个训练交易日、20 个样本外交易日、20 个滚动步长和 3 个样本外窗口。",
    };
  }
  return { ok: true, value: parsed };
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function formatParameterSummary(parameters: Record<string, unknown>) {
  const entries = Object.entries(parameters);
  if (!entries.length) {
    return "-";
  }
  return entries.map(([key, value]) => `${key}: ${String(value)}`).join(", ");
}

function dataDependencyStatusText(status: string) {
  if (status === "ready") {
    return "可用";
  }
  if (status === "missing") {
    return "缺失";
  }
  return status;
}

function researchJobStatusText(status: JobStatus) {
  const labels: Record<JobStatus, string> = {
    queued: "等待执行",
    running: "正在执行",
    succeeded: "已完成",
    failed: "执行失败",
    cancelled: "已取消",
    timed_out: "执行超时",
  };
  return labels[status];
}

function researchJobStatusTone(status: JobStatus): StatusTone {
  if (status === "succeeded") {
    return "ok";
  }
  if (status === "failed" || status === "timed_out") {
    return "failed";
  }
  if (status === "queued" || status === "running") {
    return "degraded";
  }
  return "neutral";
}

function researchJobStepText(step: string) {
  const labels: Record<string, string> = {
    execute: "领取任务",
    validate_input: "校验输入",
    prepare_snapshot: "准备数据快照",
    run_sandbox: "沙箱执行",
    persist_result: "保存研究记录",
    waiting_retry: "等待重试",
  };
  return labels[step] ?? step;
}

function researchReviewStatusText(status: string) {
  if (status === "pending") {
    return "待复核";
  }
  if (status === "approved") {
    return "已批准";
  }
  if (status === "rejected") {
    return "已驳回";
  }
  return status;
}

function researchRunTypeText(runType: string) {
  if (runType === "python_backtest") {
    return "Python 回测";
  }
  if (runType === "python_parameter_scan") {
    return "参数扫描";
  }
  if (runType === "python_vectorized_scan") {
    return "向量化快速扫描";
  }
  if (runType === "python_strategy_validation") {
    return "滚动策略验收";
  }
  if (runType === "qlib_workflow") {
    return "Qlib 原生因子研究";
  }
  return runType;
}

function researchHistoryMetricValue(
  run: ResearchHistoryItemRead,
  key: string,
) {
  const value = run.metrics?.[key];
  return typeof value === "string" || typeof value === "number"
    ? value
    : undefined;
}

function researchQualityStatusText(status: ResearchRunRead["quality_status"]) {
  if (status === "ready") {
    return "质量门禁通过";
  }
  if (status === "blocked") {
    return "质量门禁未通过";
  }
  if (status === "review") {
    return "质量门禁需关注";
  }
  return "质量待重新评估";
}

function researchQualityStatusTone(
  status: ResearchRunRead["quality_status"],
): StatusTone {
  if (status === "ready") {
    return "ok";
  }
  if (status === "blocked") {
    return "failed";
  }
  if (status === "review") {
    return "degraded";
  }
  return "neutral";
}

function researchQualityFindingSummary(
  findings: ResearchRunRead["quality_findings"],
) {
  const messages = findings
    .filter((finding) => finding.severity !== "info")
    .map((finding) => finding.message.replace(/[。；]+$/u, ""));
  return messages.length > 0 ? `${messages.join("；")}。` : "";
}

type ReviewTarget = ResearchRunRead["review_status"] | null;

function ResearchRunReviewControls({
  researchRun,
  isSubmitting,
  onSubmit,
  showQuality = true,
}: {
  researchRun: ResearchRunRead;
  isSubmitting: boolean;
  onSubmit: (
    status: ResearchRunRead["review_status"],
    note?: string,
  ) => Promise<ResearchRunRead>;
  showQuality?: boolean;
}) {
  const [target, setTarget] = useState<ReviewTarget>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const qualityReady =
    researchRun.quality_status === "ready" ||
    researchRun.quality_status === "review";

  function openReview(targetStatus: Exclude<ReviewTarget, null>) {
    setTarget(targetStatus);
    setNote("");
    setError(null);
  }

  async function handleReviewSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    event.stopPropagation();
    if (!target) {
      return;
    }
    const normalizedNote = note.trim();
    if (target !== "approved" && normalizedNote.length < 5) {
      setError("请填写至少 5 个字符的复核说明。");
      return;
    }
    setError(null);
    try {
      await onSubmit(target, normalizedNote || undefined);
      setTarget(null);
      setNote("");
    } catch (caughtError: unknown) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "研究复核提交失败，请刷新后重试。",
      );
    }
  }

  return (
    <>
      {showQuality ? (
        <StatusPill tone={researchQualityStatusTone(researchRun.quality_status)}>
          {researchQualityStatusText(researchRun.quality_status)}
        </StatusPill>
      ) : null}
      {researchRun.review_status === "pending" ? (
        <>
          <Button
            disabled={!qualityReady || isSubmitting}
            size="sm"
            title={
              qualityReady
                ? "批准该研究运行"
                : "请先处理研究质量阻断项，再重新运行研究任务。"
            }
            type="button"
            onClick={() => openReview("approved")}
          >
            批准
          </Button>
          <Button
            disabled={isSubmitting}
            size="sm"
            type="button"
            variant="outline"
            onClick={() => openReview("rejected")}
          >
            驳回
          </Button>
        </>
      ) : (
        <Button
          disabled={isSubmitting}
          size="sm"
          type="button"
          variant="outline"
          onClick={() => openReview("pending")}
        >
          重新打开复核
        </Button>
      )}

      <Dialog
        open={target !== null}
        onOpenChange={(open) => {
          if (!open && !isSubmitting) {
            setTarget(null);
            setError(null);
          }
        }}
      >
        <DialogContent>
          <form className="flex flex-col gap-6" onSubmit={handleReviewSubmit}>
            <DialogHeader>
              <DialogTitle>{researchReviewActionTitle(target)}</DialogTitle>
              <DialogDescription>
                {researchReviewActionDescription(target, researchRun)}
              </DialogDescription>
            </DialogHeader>

            {error ? (
              <Alert variant="destructive">
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            ) : null}

            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="research-run-review-note">
                  复核说明{target === "approved" ? "（可选）" : ""}
                </FieldLabel>
                <Textarea
                  id="research-run-review-note"
                  maxLength={2000}
                  placeholder={researchReviewNotePlaceholder(target)}
                  rows={5}
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                />
                <FieldDescription>
                  记录关键假设、异常或下一步验证动作，便于以后复盘和审计。
                </FieldDescription>
              </Field>
            </FieldGroup>

            <DialogFooter>
              <Button
                disabled={isSubmitting}
                type="button"
                variant="outline"
                onClick={() => setTarget(null)}
              >
                取消
              </Button>
              <Button disabled={isSubmitting} type="submit">
                {isSubmitting ? "正在提交..." : "确认提交"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

function FactorModelPublishControls({
  researchRun,
  release,
  isSubmitting,
  onSubmit,
}: {
  researchRun: ResearchRunRead;
  release?: FactorModelReleaseRead;
  isSubmitting: boolean;
  onSubmit: (
    payload: FactorModelReleaseCreate,
  ) => Promise<FactorModelReleaseRead>;
}) {
  const artifact = researchRun.artifacts.find(
    (item) => item.kind === "factor_exposures",
  );
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(`${researchRun.name} 因子模型`);
  const [version, setVersion] = useState("v1");
  const [asOf, setAsOf] = useState(() => {
    const artifactAsOf = artifact?.metadata.last_as_of;
    return typeof artifactAsOf === "string"
      ? artifactAsOf
      : researchRun.end_date;
  });
  const [error, setError] = useState<string | null>(null);

  if (!artifact) {
    return null;
  }
  if (release) {
    return (
      <>
        <StatusPill tone="ok">因子模型已发布</StatusPill>
        <StatusPill
          tone={release.factor_risk_status === "ready" ? "ok" : "degraded"}
        >
          {release.factor_risk_status === "ready"
            ? `${release.factor_return_observation_count} 期因子风险就绪`
            : "因子收益历史不足"}
        </StatusPill>
        {release.factor_risk_status === "ready" ? (
          <>
            <StatusPill
              tone={
                release.industry_control_status === "ready"
                  ? "ok"
                  : "degraded"
              }
            >
              {release.industry_control_status === "ready"
                ? "行业控制已启用"
                : "行业控制不足"}
            </StatusPill>
            {Object.entries(release.categorical_control_statuses ?? {})
              .filter(([controlCode]) => controlCode !== "industry")
              .map(([controlCode, status]) => (
                <StatusPill
                  key={controlCode}
                  tone={
                    status === "ready"
                      ? "ok"
                      : status === "not_applicable"
                        ? "neutral"
                        : "degraded"
                  }
                >
                  {categoricalControlLabel(controlCode)} ·{" "}
                  {status === "ready"
                    ? "已启用"
                    : status === "not_applicable"
                      ? "单一类别"
                      : "证据不足"}
                </StatusPill>
              ))}
            <StatusPill
              tone={
                release.specific_risk_status === "ready" ? "ok" : "degraded"
              }
            >
              {release.specific_risk_status === "ready"
                ? "特异风险已估计"
                : "特异风险历史不足"}
            </StatusPill>
          </>
        ) : null}
        <Badge
          title={
            `${release.factor_definitions.map((item) => item.name).join("、")} · ` +
            `${release.universe_size} 个证券 · ${release.exposure_date_count} 个载荷日` +
            (release.regression_weight_scheme
              ? ` · ${release.regression_weight_scheme}`
              : "")
          }
          variant="outline"
        >
          {release.model_code}
        </Badge>
      </>
    );
  }
  if (researchRun.review_status !== "approved") {
    return <StatusPill tone="neutral">批准后可发布因子</StatusPill>;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    event.stopPropagation();
    const normalizedName = name.trim();
    const normalizedVersion = version.trim();
    if (!normalizedName || !normalizedVersion) {
      setError("请填写模型名称和版本。");
      return;
    }
    setError(null);
    try {
      await onSubmit({
        name: normalizedName,
        version: normalizedVersion,
        as_of: asOf,
      });
      setOpen(false);
    } catch (caughtError: unknown) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "因子模型发布失败，请检查制品后重试。",
      );
    }
  }

  const nameId = `factor-model-name-${researchRun.id}`;
  const versionId = `factor-model-version-${researchRun.id}`;
  const asOfId = `factor-model-as-of-${researchRun.id}`;
  return (
    <>
      <Button
        disabled={isSubmitting}
        size="sm"
        type="button"
        variant="outline"
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
      >
        发布因子模型
      </Button>
      <Dialog
        open={open}
        onOpenChange={(nextOpen) => {
          if (!isSubmitting) {
            setOpen(nextOpen);
            setError(null);
          }
        }}
      >
        <DialogContent>
          <form className="flex flex-col gap-6" onSubmit={handleSubmit}>
            <DialogHeader>
              <DialogTitle>发布正式因子模型</DialogTitle>
              <DialogDescription>
                从已批准研究的不可变制品发布 zscore 横截面载荷。系统会校验永久证券身份、
                历史覆盖、均值和标准差；具备足够下一交易日收益标签时，同时生成收缩因子协方差
                和组合风险贡献。发布后才能进入风险预算。
              </DialogDescription>
            </DialogHeader>
            {error ? (
              <Alert variant="destructive">
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            ) : null}
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor={nameId}>模型名称</FieldLabel>
                <Input
                  id={nameId}
                  maxLength={160}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor={versionId}>模型版本</FieldLabel>
                <Input
                  id={versionId}
                  maxLength={80}
                  value={version}
                  onChange={(event) => setVersion(event.target.value)}
                />
                <FieldDescription>
                  版本用于人工识别；系统另生成包含日期和哈希的不可变 model_code。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor={asOfId}>载荷日期</FieldLabel>
                <DatePicker
                  aria-label={`选择 ${researchRun.name} 因子载荷日期`}
                  id={asOfId}
                  value={asOf}
                  onChange={setAsOf}
                />
              </Field>
            </FieldGroup>
            <DialogFooter>
              <Button
                disabled={isSubmitting}
                type="button"
                variant="outline"
                onClick={() => setOpen(false)}
              >
                取消
              </Button>
              <Button disabled={isSubmitting} type="submit">
                {isSubmitting ? "正在发布..." : "确认发布"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

function categoricalControlLabel(controlCode: string) {
  return (
    {
      country: "国家/地区",
      fundamental_profitability: "盈利能力",
      fundamental_leverage: "杠杆",
    }[controlCode] ?? controlCode
  );
}

function researchReviewActionTitle(target: ReviewTarget) {
  if (target === "approved") {
    return "批准研究运行";
  }
  if (target === "rejected") {
    return "驳回研究运行";
  }
  return "重新打开复核";
}

function researchReviewActionDescription(
  target: ReviewTarget,
  researchRun: ResearchRunRead,
) {
  if (target === "approved") {
    const qualityCopy =
      researchRun.quality_status === "ready"
        ? "质量门禁已通过"
        : "质量门禁没有阻断项，但仍有需要人工确认的事项";
    return `${qualityCopy}。批准后，运行 ${researchRun.id.slice(0, 8)} 可作为后续策略判断的正式依据。`;
  }
  if (target === "rejected") {
    return "驳回不会删除运行和制品；请说明问题，避免后续误用该结果。";
  }
  return "重新打开后可再次检查数据、参数和交易假设，并形成新的复核结论。";
}

function researchReviewNotePlaceholder(target: ReviewTarget) {
  if (target === "approved") {
    return "例如：已核对数据区间、费用模型和主要回撤。";
  }
  if (target === "rejected") {
    return "例如：样本外区间不足，需要补充验证。";
  }
  return "例如：补充最新行情后重新检查收益与回撤。";
}

function dataItemHref(dataItemCode: string) {
  return `/data/items?dataset=${encodeURIComponent(dataItemCode)}`;
}

function dataDependencyActionText(dataItemCode: string) {
  if (dataItemCode === "cn_a_daily_bars") {
    return "同步行情数据";
  }
  if (dataItemCode === "llm_announcement_factors") {
    return "查看 LLM 因子记录";
  }
  return "检查数据项";
}

function tradeSideText(side: string) {
  if (side === "buy") {
    return "买入";
  }
  if (side === "sell") {
    return "卖出";
  }
  return side;
}

function formatRecordValues(values: Record<string, unknown>) {
  const entries = Object.entries(values);
  if (!entries.length) {
    return "-";
  }
  return entries.map(([key, value]) => `${key}: ${String(value)}`).join(", ");
}

function numericChartMetric(value: string | number | undefined) {
  if (value === undefined) {
    return null;
  }
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

function formatArtifactPreview(content: unknown) {
  if (typeof content === "string") {
    return content;
  }
  return JSON.stringify(content, null, 2);
}

function strategyEvidenceItems(strategy: StrategyRead) {
  return [
    { label: "版本", value: `版本 ${strategy.current_version?.version ?? "未配置"}` },
    {
      label: "回看窗口",
      value: String(strategy.current_version?.parameters.lookback ?? "-"),
    },
    {
      label: "阈值",
      value: String(strategy.current_version?.parameters.threshold ?? "-"),
    },
  ];
}

type LifecycleAction = "active" | "paused" | "retired";

function StrategyLifecycleControls({
  accessToken,
  onStrategiesChanged,
  strategy,
}: {
  accessToken: string;
  onStrategiesChanged?: (strategyCode: string) => Promise<void>;
  strategy: StrategyRead;
}) {
  const version = strategy.current_version;
  const [targetStatus, setTargetStatus] = useState<LifecycleAction | null>(null);
  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyChecks, setHistoryChecks] = useState<
    StrategyHealthCheckRead[] | null
  >(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);

  if (!version) {
    return null;
  }
  const strategyVersion = version;

  async function refreshStrategies() {
    await onStrategiesChanged?.(strategy.code);
  }

  async function checkHealth() {
    setIsSubmitting(true);
    setError(null);
    try {
      await checkStrategyVersionHealth(
        accessToken,
        strategy.id,
        strategyVersion.id,
      );
      setHistoryChecks(null);
      await refreshStrategies();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "策略健康检查失败。",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  async function openHealthHistory() {
    setHistoryOpen(true);
    setHistoryError(null);
    setIsHistoryLoading(true);
    try {
      setHistoryChecks(
        await fetchStrategyVersionHealthChecks(
          accessToken,
          strategy.id,
          strategyVersion.id,
        ),
      );
    } catch (requestError) {
      setHistoryError(
        requestError instanceof Error
          ? requestError.message
          : "健康检查历史加载失败。",
      );
    } finally {
      setIsHistoryLoading(false);
    }
  }

  function openLifecycleDialog(target: LifecycleAction) {
    setError(null);
    setTargetStatus(target);
    setReason(defaultLifecycleReason(target));
  }

  async function submitLifecycleChange() {
    if (!targetStatus) {
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      await updateStrategyVersionLifecycle(
        accessToken,
        strategy.id,
        strategyVersion.id,
        {
          target_status: targetStatus,
          reason: reason.trim(),
          expected_version: strategyVersion.lifecycle_version ?? 0,
        },
      );
      setTargetStatus(null);
      await refreshStrategies();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "策略生命周期更新失败。",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mt-4 border-t border-border/70 pt-4">
      <div className="flex flex-wrap gap-2">
        <Button
          disabled={isSubmitting}
          onClick={checkHealth}
          size="sm"
          type="button"
          variant="outline"
        >
          {isSubmitting ? "正在处理..." : "重新检查健康度"}
        </Button>
        <Button
          disabled={isSubmitting}
          onClick={openHealthHistory}
          size="sm"
          type="button"
          variant="ghost"
        >
          检查历史
        </Button>
        {version.lifecycle_status === "active" ? (
          <Button
            disabled={isSubmitting}
            onClick={() => openLifecycleDialog("paused")}
            size="sm"
            type="button"
            variant="outline"
          >
            暂停版本
          </Button>
        ) : version.lifecycle_status === "paused" ? (
          <Button
            disabled={isSubmitting}
            onClick={() => openLifecycleDialog("active")}
            size="sm"
            type="button"
          >
            恢复版本
          </Button>
        ) : null}
        {version.lifecycle_status !== "retired" ? (
          <Button
            disabled={isSubmitting}
            onClick={() => openLifecycleDialog("retired")}
            size="sm"
            type="button"
            variant="destructive"
          >
            永久退役
          </Button>
        ) : null}
      </div>
      {(version.health_findings ?? []).length > 0 ? (
        <ul className="mt-3 space-y-1 text-xs leading-5 text-muted-foreground">
          {(version.health_findings ?? []).map((finding) => (
            <li key={`${finding.code}-${finding.message}`}>• {finding.message}</li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-xs leading-5 text-muted-foreground">
          当前版本通过生命周期、晋级证据、验证时效与数据依赖检查。
        </p>
      )}
      {error ? (
        <Alert className="mt-3" variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
      <Dialog
        open={targetStatus !== null}
        onOpenChange={(open) => {
          if (!open && !isSubmitting) {
            setTargetStatus(null);
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{lifecycleActionTitle(targetStatus)}</DialogTitle>
            <DialogDescription>
              {targetStatus === "retired"
                ? "退役不可撤销；历史运行与证据仍会保留，但版本不能再次进入交易准入。"
                : "系统会记录操作原因和版本号，并在恢复时重新核验策略健康度。"}
            </DialogDescription>
          </DialogHeader>
          <Field>
            <FieldLabel htmlFor={`strategy-lifecycle-reason-${version.id}`}>
              操作原因
            </FieldLabel>
            <Textarea
              id={`strategy-lifecycle-reason-${version.id}`}
              onChange={(event) => setReason(event.target.value)}
              rows={3}
              value={reason}
            />
          </Field>
          <DialogFooter>
            <Button
              disabled={isSubmitting}
              onClick={() => setTargetStatus(null)}
              type="button"
              variant="outline"
            >
              取消
            </Button>
            <Button
              disabled={isSubmitting || reason.trim().length < 5}
              onClick={submitLifecycleChange}
              type="button"
              variant={targetStatus === "retired" ? "destructive" : "default"}
            >
              {isSubmitting ? "正在更新..." : "确认更新"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={historyOpen} onOpenChange={setHistoryOpen}>
        <DialogContent className="sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle>策略健康检查历史</DialogTitle>
            <DialogDescription>
              记录人工、定时扫描和交易准入检查；定时阻断只会自动暂停，修复后仍需人工恢复。
            </DialogDescription>
          </DialogHeader>
          {isHistoryLoading ? (
            <LoadingState>正在读取不可变健康检查记录…</LoadingState>
          ) : historyError ? (
            <Alert variant="destructive">
              <AlertDescription>{historyError}</AlertDescription>
            </Alert>
          ) : historyChecks?.length ? (
            <div className="max-h-[60vh] overflow-auto rounded-md border border-border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>检查时间</TableHead>
                    <TableHead>来源</TableHead>
                    <TableHead>结果</TableHead>
                    <TableHead>处置</TableHead>
                    <TableHead className="min-w-64">主要发现</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {historyChecks.map((check) => (
                    <TableRow key={check.id}>
                      <TableCell className="whitespace-nowrap text-xs">
                        {formatDateTime(check.checked_at)}
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-xs">
                        {strategyHealthTriggerText(check.trigger)}
                      </TableCell>
                      <TableCell>
                        <StatusPill tone={strategyHealthTone(check.status)}>
                          {strategyHealthText(check.status)}
                        </StatusPill>
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-xs">
                        {strategyHealthAutoActionText(check.auto_action)}
                      </TableCell>
                      <TableCell className="text-xs leading-5 text-muted-foreground">
                        {check.findings[0]?.message ??
                          "生命周期、晋级证据、验证时效与数据依赖均通过。"}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : (
            <EmptyState title="暂无健康检查历史">
              完成人工检查或等待每日定时扫描后，系统会在这里保留检查证据。
            </EmptyState>
          )}
          <DialogFooter>
            <Button
              onClick={() => setHistoryOpen(false)}
              type="button"
              variant="outline"
            >
              完成查看
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function strategyLifecycleText(
  status: StrategyVersionRead["lifecycle_status"] | undefined,
) {
  if (status === "active") {
    return "活动";
  }
  if (status === "paused") {
    return "已暂停";
  }
  if (status === "retired") {
    return "已退役";
  }
  return "待配置";
}

function strategyLifecycleTone(
  status: StrategyVersionRead["lifecycle_status"] | undefined,
): StatusTone {
  return status === "active" ? "ok" : status === "paused" ? "degraded" : "neutral";
}

function strategyHealthText(
  status: StrategyVersionRead["health_status"] | undefined,
) {
  if (status === "healthy") {
    return "健康";
  }
  if (status === "attention") {
    return "需关注";
  }
  if (status === "blocked") {
    return "已阻断";
  }
  return "待检查";
}

function strategyHealthTone(
  status: StrategyVersionRead["health_status"] | undefined,
): StatusTone {
  if (status === "healthy") {
    return "ok";
  }
  if (status === "attention") {
    return "degraded";
  }
  if (status === "blocked") {
    return "failed";
  }
  return "neutral";
}

function strategyHealthTriggerText(
  trigger: StrategyHealthCheckRead["trigger"],
) {
  if (trigger === "scheduled") {
    return "每日扫描";
  }
  if (trigger === "manual") {
    return "人工检查";
  }
  if (trigger === "lifecycle_resume") {
    return "恢复前检查";
  }
  if (trigger === "live_admission") {
    return "实盘准入";
  }
  if (trigger === "order_submission") {
    return "订单提交";
  }
  return "系统检查";
}

function strategyHealthAutoActionText(
  action: StrategyHealthCheckRead["auto_action"],
) {
  if (action === "paused") {
    return "已自动暂停";
  }
  if (action === "review_required") {
    return "等待人工复核";
  }
  return "无需处置";
}

function lifecycleActionTitle(target: LifecycleAction | null) {
  if (target === "active") {
    return "恢复策略版本";
  }
  if (target === "paused") {
    return "暂停策略版本";
  }
  return "永久退役策略版本";
}

function defaultLifecycleReason(target: LifecycleAction) {
  if (target === "active") {
    return "最新健康检查已通过，恢复进入研究与交易准入流程。";
  }
  if (target === "paused") {
    return "暂停新的交易准入，等待进一步复核策略表现与数据依赖。";
  }
  return "策略假设已失效，永久停止该版本进入新的交易准入。";
}
