"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  cancelJob,
  createQlibWorkflowJob,
  createPythonBacktestJob,
  createPythonParameterScanJob,
  createPythonStrategyValidationJob,
  createPythonVectorizedScanJob,
  fetchJob,
  fetchJobs,
  fetchFactorModelReleases,
  fetchResearchArtifactJson,
  fetchResearchHistory,
  fetchResearchRun,
  fetchResearchRuns,
  publishFactorModelRelease,
  promoteStrategyVersion,
  reviewResearchRun,
} from "@/lib/api/research";
import type {
  PythonBacktestCreate,
  PythonBacktestParameterScanCreate,
  PythonBacktestParameterScanRead,
  PythonBacktestRunRead,
  QlibWorkflowCreate,
  QlibWorkflowRead,
  PythonStrategyValidationCreate,
  PythonStrategyValidationRead,
  PythonVectorizedParameterScanCreate,
  PythonVectorizedParameterScanRead,
} from "@/types/backtest";
import type { JobRunRead, JobType } from "@/types/job";
import type {
  FactorModelReleaseCreate,
  FactorModelReleaseRead,
  ResearchHistoryItemRead,
  ResearchRunRead,
} from "@/types/research";
import type {
  StrategyVersionPromotionCreate,
  StrategyVersionPromotionRead,
} from "@/types/strategy";

const POLL_INTERVAL_MS = 1_500;
const RESEARCH_JOB_TYPES = new Set<JobType>([
  "python_backtest",
  "python_parameter_scan",
  "python_vectorized_scan",
  "python_strategy_validation",
  "qlib_workflow",
]);

type SubmissionType = JobType | null;

export function usePythonResearchJobs(accessToken: string) {
  const [activeJob, setActiveJob] = useState<JobRunRead | null>(null);
  const [backtestResult, setBacktestResult] = useState<PythonBacktestRunRead | null>(null);
  const [parameterScanResult, setParameterScanResult] =
    useState<PythonBacktestParameterScanRead | null>(null);
  const [vectorizedScanResult, setVectorizedScanResult] =
    useState<PythonVectorizedParameterScanRead | null>(null);
  const [strategyValidationResult, setStrategyValidationResult] =
    useState<PythonStrategyValidationRead | null>(null);
  const [qlibWorkflowResult, setQlibWorkflowResult] =
    useState<QlibWorkflowRead | null>(null);
  const [researchRun, setResearchRun] = useState<ResearchRunRead | null>(null);
  const [researchRuns, setResearchRuns] = useState<ResearchRunRead[]>([]);
  const [researchHistory, setResearchHistory] =
    useState<ResearchHistoryItemRead[]>([]);
  const [factorModelReleases, setFactorModelReleases] = useState<
    FactorModelReleaseRead[]
  >([]);
  const [submissionType, setSubmissionType] = useState<SubmissionType>(null);
  const [isCancelling, setIsCancelling] = useState(false);
  const [isLoadingArtifact, setIsLoadingArtifact] = useState(false);
  const [isReviewing, setIsReviewing] = useState(false);
  const [isPublishingFactorModel, setIsPublishingFactorModel] = useState(false);
  const [isPromotingStrategy, setIsPromotingStrategy] = useState(false);
  const [strategyPromotion, setStrategyPromotion] =
    useState<StrategyVersionPromotionRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const submissionRef = useRef<Promise<JobRunRead> | null>(null);
  const restoreGenerationRef = useRef(0);
  const activeJobId = activeJob && isActiveJob(activeJob) ? activeJob.id : null;

  const applyJob = useCallback((job: JobRunRead) => {
    setActiveJob(job);
    if (job.status === "succeeded") {
      if (job.domain_run_id) {
        setBacktestResult(null);
        setParameterScanResult(null);
        setVectorizedScanResult(null);
        setStrategyValidationResult(null);
        setQlibWorkflowResult(null);
        setError(null);
        return;
      }
      if (job.job_type === "python_backtest" && isPythonBacktestResult(job.result)) {
        setBacktestResult(job.result);
      } else if (
        job.job_type === "python_parameter_scan" &&
        isPythonParameterScanResult(job.result)
      ) {
        setParameterScanResult(job.result);
      } else if (
        job.job_type === "python_vectorized_scan" &&
        isPythonVectorizedScanResult(job.result)
      ) {
        setVectorizedScanResult(job.result);
      } else if (
        job.job_type === "python_strategy_validation"
      ) {
        const validationResult = normalizePythonStrategyValidationResult(job.result);
        if (!validationResult) {
          setError("研究任务已完成，但返回结果不符合当前客户端契约。");
          return;
        }
        setStrategyValidationResult(validationResult);
      } else if (
        job.job_type === "qlib_workflow" &&
        isQlibWorkflowResult(job.result)
      ) {
        setQlibWorkflowResult(job.result);
      } else {
        setError("研究任务已完成，但返回结果不符合当前客户端契约。");
        return;
      }
      setError(null);
      return;
    }
    if (job.status === "failed" || job.status === "timed_out") {
      setError(job.error_message || researchJobFallbackError(job.status));
    } else if (job.status === "cancelled") {
      setError(null);
    }
  }, []);

  useEffect(() => {
    const generation = ++restoreGenerationRef.current;
    let disposed = false;
    void fetchJobs(accessToken, { limit: 20 })
      .then((jobs) => {
        if (disposed || generation !== restoreGenerationRef.current) {
          return;
        }
        const latestResearchJob = jobs.find((job) => RESEARCH_JOB_TYPES.has(job.job_type));
        if (latestResearchJob) {
          applyJob(latestResearchJob);
        }
      })
      .catch((restoreError: unknown) => {
        if (!disposed && generation === restoreGenerationRef.current) {
          setError(
            restoreError instanceof Error
              ? `恢复最近研究任务失败：${restoreError.message}`
              : "恢复最近研究任务失败。",
          );
        }
      });
    return () => {
      disposed = true;
    };
  }, [accessToken, applyJob]);

  useEffect(() => {
    let disposed = false;
    void Promise.all([
      fetchResearchRuns(accessToken, { limit: 20 }),
      fetchResearchHistory(accessToken, { limit: 20 }),
      fetchFactorModelReleases(accessToken),
    ])
      .then(([runs, history, releases]) => {
        if (!disposed) {
          setResearchRuns(runs);
          setResearchHistory(history);
          setFactorModelReleases(releases);
        }
      })
      .catch((historyError: unknown) => {
        if (!disposed) {
          setError(
            historyError instanceof Error
              ? `加载正式研究历史失败：${historyError.message}`
              : "加载正式研究历史失败。",
          );
        }
      });
    return () => {
      disposed = true;
    };
  }, [accessToken]);

  useEffect(() => {
    if (!activeJobId) {
      return;
    }
    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const poll = async () => {
      try {
        const nextJob = await fetchJob(accessToken, activeJobId);
        if (disposed) {
          return;
        }
        applyJob(nextJob);
        if (isActiveJob(nextJob)) {
          timer = setTimeout(poll, POLL_INTERVAL_MS);
        }
      } catch (pollError: unknown) {
        if (disposed) {
          return;
        }
        setError(
          pollError instanceof Error
            ? `刷新研究任务失败：${pollError.message}`
            : "刷新研究任务失败。",
        );
        timer = setTimeout(poll, POLL_INTERVAL_MS);
      }
    };

    timer = setTimeout(poll, POLL_INTERVAL_MS);
    return () => {
      disposed = true;
      if (timer) {
        clearTimeout(timer);
      }
    };
  }, [accessToken, activeJobId, applyJob]);

  useEffect(() => {
    if (activeJob?.status !== "succeeded" || !activeJob.domain_run_id) {
      setResearchRun(null);
      setIsLoadingArtifact(false);
      return;
    }
    const researchRunId = activeJob.domain_run_id;
    const jobType = activeJob.job_type;
    let disposed = false;
    setIsLoadingArtifact(true);
    void (async () => {
      try {
        const run = await fetchResearchRun(accessToken, researchRunId);
        if (disposed) {
          return;
        }
        setResearchRun(run);
        setResearchRuns((currentRuns) => upsertResearchRun(currentRuns, run));
        setResearchHistory((currentHistory) =>
          upsertResearchHistory(
            currentHistory,
            researchRunToHistoryItem(run),
          ),
        );
        const resultArtifact = run.artifacts.find(
          (artifact) => artifact.kind === "result",
        );
        if (!resultArtifact) {
          throw new Error("正式研究记录缺少 result 制品。");
        }
        const result = await fetchResearchArtifactJson<Record<string, unknown>>(
          accessToken,
          resultArtifact,
        );
        if (disposed) {
          return;
        }
        if (
          jobType === "python_backtest" &&
          isPythonBacktestResult(result)
        ) {
          setBacktestResult(result);
          setParameterScanResult(null);
          setVectorizedScanResult(null);
          setStrategyValidationResult(null);
          setQlibWorkflowResult(null);
        } else if (
          jobType === "python_parameter_scan" &&
          isPythonParameterScanResult(result)
        ) {
          setParameterScanResult(result);
          setBacktestResult(null);
          setVectorizedScanResult(null);
          setStrategyValidationResult(null);
          setQlibWorkflowResult(null);
        } else if (
          jobType === "python_vectorized_scan" &&
          isPythonVectorizedScanResult(result)
        ) {
          setVectorizedScanResult(result);
          setBacktestResult(null);
          setParameterScanResult(null);
          setStrategyValidationResult(null);
          setQlibWorkflowResult(null);
        } else if (jobType === "python_strategy_validation") {
          const validationResult = normalizePythonStrategyValidationResult(result);
          if (!validationResult) {
            throw new Error("result 制品不符合当前策略验收契约。");
          }
          setStrategyValidationResult(validationResult);
          setBacktestResult(null);
          setParameterScanResult(null);
          setVectorizedScanResult(null);
          setQlibWorkflowResult(null);
        } else if (
          jobType === "qlib_workflow" &&
          isQlibWorkflowResult(result)
        ) {
          setQlibWorkflowResult(result);
          setBacktestResult(null);
          setParameterScanResult(null);
          setVectorizedScanResult(null);
          setStrategyValidationResult(null);
        } else {
          throw new Error("result 制品不符合当前研究结果契约。");
        }
        setError(null);
      } catch (artifactError: unknown) {
        if (!disposed) {
          setError(
            artifactError instanceof Error
              ? `读取权威研究制品失败：${artifactError.message}`
              : "读取权威研究制品失败。",
          );
        }
      } finally {
        if (!disposed) {
          setIsLoadingArtifact(false);
        }
      }
    })();
    return () => {
      disposed = true;
    };
  }, [
    accessToken,
    activeJob?.domain_run_id,
    activeJob?.job_type,
    activeJob?.status,
  ]);

  const submit = useCallback(
    async (
      jobType: JobType,
      request: () => Promise<JobRunRead>,
    ): Promise<JobRunRead> => {
      if (submissionRef.current) {
        return submissionRef.current;
      }
      restoreGenerationRef.current += 1;
      setResearchRun(null);
      setBacktestResult(null);
      setParameterScanResult(null);
      setVectorizedScanResult(null);
      setStrategyValidationResult(null);
      setQlibWorkflowResult(null);
      setSubmissionType(jobType);
      setError(null);
      const submission = request();
      submissionRef.current = submission;
      try {
        const job = await submission;
        applyJob(job);
        return job;
      } finally {
        submissionRef.current = null;
        setSubmissionType(null);
      }
    },
    [applyJob],
  );

  const submitBacktest = useCallback(
    (payload: PythonBacktestCreate) =>
      submit("python_backtest", () => createPythonBacktestJob(accessToken, payload)),
    [accessToken, submit],
  );

  const submitParameterScan = useCallback(
    (payload: PythonBacktestParameterScanCreate) =>
      submit("python_parameter_scan", () =>
        createPythonParameterScanJob(accessToken, payload),
      ),
    [accessToken, submit],
  );

  const submitVectorizedScan = useCallback(
    (payload: PythonVectorizedParameterScanCreate) =>
      submit("python_vectorized_scan", () =>
        createPythonVectorizedScanJob(accessToken, payload),
      ),
    [accessToken, submit],
  );

  const submitStrategyValidation = useCallback(
    (payload: PythonStrategyValidationCreate) =>
      submit("python_strategy_validation", () =>
        createPythonStrategyValidationJob(accessToken, payload),
      ),
    [accessToken, submit],
  );

  const submitQlibWorkflow = useCallback(
    (payload: QlibWorkflowCreate) =>
      submit("qlib_workflow", () =>
        createQlibWorkflowJob(accessToken, payload),
      ),
    [accessToken, submit],
  );

  const cancelActiveJob = useCallback(async () => {
    if (!activeJob || !isActiveJob(activeJob) || isCancelling) {
      return;
    }
    setIsCancelling(true);
    setError(null);
    try {
      const cancelledJob = await cancelJob(accessToken, activeJob.id);
      applyJob(cancelledJob);
    } finally {
      setIsCancelling(false);
    }
  }, [accessToken, activeJob, applyJob, isCancelling]);

  const submitResearchReview = useCallback(
    async (
      targetRun: ResearchRunRead,
      reviewStatus: ResearchRunRead["review_status"],
      note?: string,
    ): Promise<ResearchRunRead> => {
      if (isReviewing) {
        throw new Error("复核请求正在提交，请勿重复操作。");
      }
      setIsReviewing(true);
      try {
        const reviewedRun = await reviewResearchRun(
          accessToken,
          targetRun.id,
          {
            review_status: reviewStatus,
            note,
            expected_review_version: targetRun.review_version,
          },
        );
        setResearchRun((currentRun) =>
          currentRun?.id === reviewedRun.id ? reviewedRun : currentRun,
        );
        setResearchRuns((currentRuns) =>
          upsertResearchRun(currentRuns, reviewedRun),
        );
        setResearchHistory((currentHistory) =>
          upsertResearchHistory(
            currentHistory,
            researchRunToHistoryItem(reviewedRun),
          ),
        );
        return reviewedRun;
      } finally {
        setIsReviewing(false);
      }
    },
    [accessToken, isReviewing],
  );

  const publishResearchFactorModel = useCallback(
    async (
      targetRun: ResearchRunRead,
      payload: FactorModelReleaseCreate,
    ): Promise<FactorModelReleaseRead> => {
      if (isPublishingFactorModel) {
        throw new Error("因子模型正在发布，请勿重复操作。");
      }
      setIsPublishingFactorModel(true);
      try {
        const release = await publishFactorModelRelease(
          accessToken,
          targetRun.id,
          payload,
        );
        setFactorModelReleases((currentReleases) => [
          release,
          ...currentReleases.filter((item) => item.id !== release.id),
        ]);
        return release;
      } finally {
        setIsPublishingFactorModel(false);
      }
    },
    [accessToken, isPublishingFactorModel],
  );

  const promoteResearchStrategyVersion = useCallback(
    async (
      targetRun: ResearchRunRead,
      payload: StrategyVersionPromotionCreate,
    ): Promise<StrategyVersionPromotionRead> => {
      if (isPromotingStrategy) {
        throw new Error("策略版本正在晋级，请勿重复操作。");
      }
      setIsPromotingStrategy(true);
      try {
        const promotion = await promoteStrategyVersion(
          accessToken,
          targetRun.id,
          payload,
        );
        setStrategyPromotion(promotion);
        return promotion;
      } finally {
        setIsPromotingStrategy(false);
      }
    },
    [accessToken, isPromotingStrategy],
  );

  const isBacktestRunning =
    submissionType === "python_backtest" ||
    (activeJob?.job_type === "python_backtest" && isActiveJob(activeJob));
  const isParameterScanRunning =
    submissionType === "python_parameter_scan" ||
    (activeJob?.job_type === "python_parameter_scan" && isActiveJob(activeJob));
  const isStrategyValidationRunning =
    submissionType === "python_strategy_validation" ||
    (activeJob?.job_type === "python_strategy_validation" &&
      isActiveJob(activeJob));
  const isVectorizedScanRunning =
    submissionType === "python_vectorized_scan" ||
    (activeJob?.job_type === "python_vectorized_scan" &&
      isActiveJob(activeJob));
  const isQlibWorkflowRunning =
    submissionType === "qlib_workflow" ||
    (activeJob?.job_type === "qlib_workflow" && isActiveJob(activeJob));

  return {
    activeJob,
    backtestResult,
    parameterScanResult,
    vectorizedScanResult,
    strategyValidationResult,
    qlibWorkflowResult,
    researchRun,
    researchRuns,
    researchHistory,
    factorModelReleases,
    isBacktestRunning,
    isParameterScanRunning,
    isVectorizedScanRunning,
    isStrategyValidationRunning,
    isQlibWorkflowRunning,
    isCancelling,
    isLoadingArtifact,
    isReviewing,
    isPublishingFactorModel,
    isPromotingStrategy,
    strategyPromotion,
    error,
    clearError: () => setError(null),
    submitBacktest,
    submitParameterScan,
    submitVectorizedScan,
    submitStrategyValidation,
    submitQlibWorkflow,
    cancelActiveJob,
    submitResearchReview,
    publishResearchFactorModel,
    promoteResearchStrategyVersion,
  };
}

function researchRunToHistoryItem(
  run: ResearchRunRead,
): ResearchHistoryItemRead {
  return {
    id: run.id,
    source_type: "formal",
    job_run_id: run.job_run_id,
    run_type: run.run_type,
    name: run.name,
    status: run.status,
    review_status: run.review_status,
    quality_status: run.quality_status,
    quality_policy_version: run.quality_policy_version,
    engine: run.engine,
    market: run.market,
    universe: run.universe,
    start_date: run.start_date,
    end_date: run.end_date,
    metrics: run.metrics,
    summary: run.summary,
    environment_hash: run.environment_hash,
    dataset_snapshot_id: run.dataset_snapshot_id,
    dataset_read_mode: run.dataset_read_mode,
    artifact_count: run.artifacts.length,
    review_supported: true,
    is_shared_legacy: false,
    created_at: run.created_at,
  };
}

function upsertResearchHistory(
  history: ResearchHistoryItemRead[],
  nextItem: ResearchHistoryItemRead,
): ResearchHistoryItemRead[] {
  return [
    nextItem,
    ...history.filter((item) => item.id !== nextItem.id),
  ].sort((left, right) =>
    String(right.created_at).localeCompare(String(left.created_at)),
  );
}

function upsertResearchRun(
  runs: ResearchRunRead[],
  nextRun: ResearchRunRead,
): ResearchRunRead[] {
  return [
    nextRun,
    ...runs.filter((run) => run.id !== nextRun.id),
  ].sort((left, right) =>
    String(right.created_at).localeCompare(String(left.created_at)),
  );
}

export function isActiveJob(job: JobRunRead): boolean {
  return job.status === "queued" || job.status === "running";
}

function isPythonBacktestResult(
  value: Record<string, unknown> | null,
): value is PythonBacktestRunRead {
  return Boolean(
    value &&
      value.engine === "python_research_v1" &&
      Array.isArray(value.trades) &&
      Array.isArray(value.data_dependencies),
  );
}

function isPythonParameterScanResult(
  value: Record<string, unknown> | null,
): value is PythonBacktestParameterScanRead {
  return Boolean(
    value &&
      typeof value.candidate_count === "number" &&
      Array.isArray(value.results) &&
      typeof value.sort_metric === "string",
  );
}

function isPythonVectorizedScanResult(
  value: Record<string, unknown> | null,
): value is PythonVectorizedParameterScanRead {
  return Boolean(
    value &&
      value.engine === "vectorbt-target-weight-scan-v1" &&
      value.contract === "wealthquant-vectorized-target-weights-v1" &&
      typeof value.contract_status === "string" &&
      isRecord(value.point_in_time_audit) &&
      isRecord(value.signal_comparison) &&
      isRecord(value.order_replay) &&
      Array.isArray(value.results),
  );
}

function isQlibWorkflowResult(
  value: Record<string, unknown> | null,
): value is QlibWorkflowRead {
  return Boolean(
    value &&
      value.engine === "microsoft_qlib_native_v0.9.7" &&
      value.contract === "wealthquant.qlib-native-workflow.v1" &&
      isRecord(value.segments) &&
      isRecord(value.metrics) &&
      isRecord(value.qlib_recorder) &&
      Array.isArray(value.records) &&
      Array.isArray(value.findings) &&
      value.promotion_eligible === false,
  );
}

function normalizePythonStrategyValidationResult(
  value: Record<string, unknown> | null,
): PythonStrategyValidationRead | null {
  if (
    !value ||
    typeof value.fold_count !== "number" ||
    !Array.isArray(value.folds) ||
    !Array.isArray(value.cost_stress) ||
    typeof value.acceptance_status !== "string"
  ) {
    return null;
  }
  if (
    value.engine === "wealthquant-walk-forward-validation-v2" &&
    isRecord(value.engine_comparison)
  ) {
    return value as unknown as PythonStrategyValidationRead;
  }
  if (value.engine !== "wealthquant-walk-forward-validation-v1") {
    return null;
  }
  const unsupportedReason =
    "历史 v1 验收没有保存 vectorbt 订单重放证据，需要按 v2 契约重新运行。";
  const foldComparison = {
    contract: "wealthquant-engine-comparison-v1",
    status: "unsupported" as const,
    canonical_engine: "python_research_v1",
    candidate_engine: "vectorbt-order-replay-v1",
    candidate_package: "vectorbt",
    candidate_version: "not-recorded",
    replay_mode: "canonical-filled-order-tape",
    event_trade_count: 0,
    candidate_order_count: 0,
    event_final_equity: 0,
    candidate_final_equity: null,
    differences: {},
    tolerances: {
      final_equity_relative: "0.0001",
      total_return_bps: "1",
      maximum_daily_equity_relative: "0.0001",
      order_count: 0,
    },
    checks: {},
    unsupported_reasons: [unsupportedReason],
    disclosure: unsupportedReason,
  };
  const legacyFindings = Array.isArray(value.findings) ? value.findings : [];
  return {
    ...value,
    acceptance_status: "blocked",
    engine_comparison: {
      contract: "wealthquant-engine-comparison-v1",
      status: "blocked",
      canonical_engine: "python_research_v1",
      candidate_engine: "vectorbt-order-replay-v1",
      candidate_package: "vectorbt",
      candidate_version: "not-recorded",
      replay_mode: "canonical-filled-order-tape",
      fold_count: value.fold_count,
      compared_fold_count: 0,
      passed_fold_count: 0,
      blocked_fold_count: value.fold_count,
      event_trade_count: 0,
      candidate_order_count: 0,
      maximum_differences: {},
      tolerances: foldComparison.tolerances,
      unsupported_reasons: [unsupportedReason],
      folds: value.folds.map(() => ({ ...foldComparison })),
      disclosure: unsupportedReason,
    },
    findings: [
      ...legacyFindings,
      {
        rule_code: "dual_engine_consistency",
        category: "strategy_validation",
        severity: "blocking",
        status: "blocked",
        actual: "not_recorded",
        threshold: "passed",
        message: unsupportedReason,
        policy_version: "personal-medium-low-frequency-validation-v2",
      },
    ],
    folds: value.folds.map((fold) => ({
      ...(isRecord(fold) ? fold : {}),
      engine_comparison: { ...foldComparison },
    })),
  } as unknown as PythonStrategyValidationRead;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function researchJobFallbackError(status: JobRunRead["status"]): string {
  return status === "timed_out" ? "研究任务执行超时。" : "研究任务执行失败。";
}
