import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  cancelJob: vi.fn(),
  createQlibWorkflowJob: vi.fn(),
  createPythonBacktestJob: vi.fn(),
  createPythonParameterScanJob: vi.fn(),
  createPythonStrategyValidationJob: vi.fn(),
  createPythonVectorizedScanJob: vi.fn(),
  fetchJob: vi.fn(),
  fetchJobs: vi.fn(),
  fetchFactorModelReleases: vi.fn(),
  fetchResearchArtifactJson: vi.fn(),
  fetchResearchHistory: vi.fn(),
  fetchResearchRun: vi.fn(),
  fetchResearchRuns: vi.fn(),
  reviewResearchRun: vi.fn(),
  publishFactorModelRelease: vi.fn(),
  promoteStrategyVersion: vi.fn(),
}));

vi.mock("@/lib/api/research", () => apiMocks);

import { usePythonResearchJobs } from "./use-python-research-jobs";

const backtestResult = {
  id: "backtest-1",
  engine: "python_research_v1",
  trades: [],
  data_dependencies: [],
  summary: "异步回测完成。",
};

const vectorizedScanResult = {
  id: "vectorized-scan-1",
  engine: "vectorbt-target-weight-scan-v1",
  contract: "wealthquant-vectorized-target-weights-v1",
  contract_status: "passed",
  point_in_time_audit: { status: "passed" },
  signal_comparison: { status: "passed" },
  order_replay: { status: "passed" },
  results: [],
  summary: "双路径扫描完成。",
};

const qlibWorkflowResult = {
  id: "qlib-run-1",
  name: "Qlib 原生因子研究",
  status: "completed",
  engine: "microsoft_qlib_native_v0.9.7",
  contract: "wealthquant.qlib-native-workflow.v1",
  segments: {
    train: { row_count: 500 },
    valid: { row_count: 120 },
    test: { row_count: 160 },
  },
  metrics: { prediction_count: 160 },
  qlib_recorder: { qlib_version: "0.9.7" },
  records: [],
  findings: [],
  promotion_eligible: false,
  summary: "Qlib 原生工作流完成。",
};

const resultArtifact = {
  id: "artifact-result-1",
  kind: "result",
  sha256: "b".repeat(64),
  content_encoding: "gzip",
};

function researchJob(
  status: "queued" | "running" | "succeeded" | "cancelled",
  result: Record<string, unknown> | null = null,
) {
  const timestamp = "2026-07-18T09:00:00+08:00";
  return {
    id: "job-1",
    job_type: "python_backtest" as const,
    queue: "research",
    status,
    progress: status === "succeeded" ? 100 : status === "running" ? 35 : 0,
    current_step: status === "running" ? "run_sandbox" : null,
    attempt: status === "queued" ? 0 : 1,
    max_attempts: 2,
    error_code: null,
    error_message: null,
    domain_run_id: status === "succeeded" ? "research-run-1" : null,
    result,
    queued_at: timestamp,
    started_at: status === "queued" ? null : timestamp,
    heartbeat_at: status === "queued" ? null : timestamp,
    finished_at:
      status === "succeeded" || status === "cancelled" ? timestamp : null,
    cancel_requested_at: status === "cancelled" ? timestamp : null,
    created_at: timestamp,
    updated_at: timestamp,
    steps: [],
  };
}

const payload = {
  name: "异步回测",
  code: "def handle_data(context, data):\n    pass",
  market: "CN",
  symbols: ["600000.SS"],
  start_date: "2026-01-01",
  end_date: "2026-05-15",
  initial_cash: "100000",
  data_items: ["cn_a_daily_bars"],
  parameters: {},
};

describe("usePythonResearchJobs", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.resetAllMocks();
    apiMocks.fetchJobs.mockResolvedValue([]);
    apiMocks.fetchFactorModelReleases.mockResolvedValue([]);
    apiMocks.fetchResearchHistory.mockResolvedValue([]);
    apiMocks.fetchResearchRuns.mockResolvedValue([]);
    apiMocks.fetchResearchArtifactJson.mockResolvedValue(backtestResult);
    apiMocks.fetchResearchRun.mockResolvedValue({
      id: "research-run-1",
      review_status: "pending",
      review_version: 0,
      review_note: null,
      reviewed_at: null,
      reviewed_by_user_id: null,
      quality_status: "ready",
      quality_findings: [],
      dataset_snapshot_id: "snapshot-1",
      dataset_read_mode: "dataset_snapshot",
      environment_hash: "a".repeat(64),
      artifacts: [resultArtifact],
    });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("页面重新加载时恢复最近已完成任务和结果", async () => {
    apiMocks.fetchJobs.mockResolvedValue([
      researchJob("succeeded", backtestResult),
    ]);
    const { result } = renderHook(() => usePythonResearchJobs("access-token"));

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(apiMocks.fetchJobs).toHaveBeenCalledWith("access-token", { limit: 20 });
    expect(result.current.activeJob?.status).toBe("succeeded");
    expect(result.current.backtestResult?.summary).toBe("异步回测完成。");
    expect(result.current.researchHistory[0]?.dataset_snapshot_id).toBe(
      "snapshot-1",
    );
    expect(apiMocks.fetchResearchRun).toHaveBeenCalledWith(
      "access-token",
      "research-run-1",
    );
    expect(result.current.researchRun?.review_status).toBe("pending");
    expect(apiMocks.fetchResearchArtifactJson).toHaveBeenCalledWith(
      "access-token",
      resultArtifact,
    );
  });

  it("恢复 v1 验收时明确阻断缺失的双引擎证据", async () => {
    apiMocks.fetchJobs.mockResolvedValue([
      {
        ...researchJob("succeeded", {
          engine: "wealthquant-walk-forward-validation-v1",
          fold_count: 1,
          cost_stress: [],
          acceptance_status: "ready",
          findings: [],
          folds: [{ fold: 1 }],
        }),
        job_type: "python_strategy_validation",
        domain_run_id: null,
      },
    ]);
    const { result } = renderHook(() => usePythonResearchJobs("access-token"));

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(result.current.strategyValidationResult?.acceptance_status).toBe(
      "blocked",
    );
    expect(
      result.current.strategyValidationResult?.engine_comparison.status,
    ).toBe("blocked");
    expect(
      result.current.strategyValidationResult?.engine_comparison
        .unsupported_reasons[0],
    ).toContain("历史 v1 验收没有保存 vectorbt");
  });

  it("页面重新加载时识别纯目标权重向量化扫描结果", async () => {
    apiMocks.fetchJobs.mockResolvedValue([
      {
        ...researchJob("succeeded", vectorizedScanResult),
        job_type: "python_vectorized_scan",
        domain_run_id: null,
      },
    ]);
    const { result } = renderHook(() => usePythonResearchJobs("access-token"));

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(result.current.vectorizedScanResult?.contract_status).toBe("passed");
    expect(result.current.vectorizedScanResult?.summary).toBe(
      "双路径扫描完成。",
    );
  });

  it("页面重新加载时识别 Qlib 原生工作流结果", async () => {
    apiMocks.fetchJobs.mockResolvedValue([
      {
        ...researchJob("succeeded", qlibWorkflowResult),
        job_type: "qlib_workflow",
        domain_run_id: null,
      },
    ]);
    const { result } = renderHook(() => usePythonResearchJobs("access-token"));

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(result.current.qlibWorkflowResult?.engine).toBe(
      "microsoft_qlib_native_v0.9.7",
    );
    expect(result.current.qlibWorkflowResult?.promotion_eligible).toBe(false);
  });

  it("提交后轮询同一任务直至成功并回填结果", async () => {
    apiMocks.createPythonBacktestJob.mockResolvedValue(researchJob("queued"));
    apiMocks.fetchJob.mockResolvedValue(
      researchJob("succeeded", backtestResult),
    );
    const { result } = renderHook(() => usePythonResearchJobs("access-token"));

    await act(async () => {
      await result.current.submitBacktest(payload);
    });
    expect(result.current.isBacktestRunning).toBe(true);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1_500);
      await Promise.resolve();
    });

    expect(apiMocks.fetchJob).toHaveBeenCalledWith("access-token", "job-1");
    expect(result.current.isBacktestRunning).toBe(false);
    expect(result.current.backtestResult?.summary).toBe("异步回测完成。");
    expect(apiMocks.fetchResearchArtifactJson).toHaveBeenCalledWith(
      "access-token",
      resultArtifact,
    );
  });

  it("运行中的任务可取消并停止轮询", async () => {
    apiMocks.createPythonBacktestJob.mockResolvedValue(researchJob("running"));
    apiMocks.cancelJob.mockResolvedValue(researchJob("cancelled"));
    const { result } = renderHook(() => usePythonResearchJobs("access-token"));

    await act(async () => {
      await result.current.submitBacktest(payload);
    });
    await act(async () => {
      await result.current.cancelActiveJob();
    });

    expect(apiMocks.cancelJob).toHaveBeenCalledWith("access-token", "job-1");
    expect(result.current.activeJob?.status).toBe("cancelled");
    expect(result.current.isBacktestRunning).toBe(false);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1_500);
    });
    expect(apiMocks.fetchJob).not.toHaveBeenCalled();
  });

  it("提交复核时携带版本号并用服务端结果刷新正式研究记录", async () => {
    apiMocks.fetchJobs.mockResolvedValue([
      researchJob("succeeded", backtestResult),
    ]);
    apiMocks.reviewResearchRun.mockResolvedValue({
      id: "research-run-1",
      review_status: "approved",
      review_version: 1,
      review_note: "已核对数据口径",
      quality_status: "ready",
      environment_hash: "a".repeat(64),
      artifacts: [resultArtifact],
    });
    const { result } = renderHook(() => usePythonResearchJobs("access-token"));

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    await act(async () => {
      const targetRun = result.current.researchRun;
      expect(targetRun).not.toBeNull();
      await result.current.submitResearchReview(
        targetRun!,
        "approved",
        "已核对数据口径",
      );
    });

    expect(apiMocks.reviewResearchRun).toHaveBeenCalledWith(
      "access-token",
      "research-run-1",
      {
        review_status: "approved",
        note: "已核对数据口径",
        expected_review_version: 0,
      },
    );
    expect(result.current.researchRun?.review_status).toBe("approved");
    expect(result.current.researchRun?.review_version).toBe(1);
  });

  it("策略晋级提交双路径证据并保存服务端晋级结果", async () => {
    apiMocks.fetchJobs.mockResolvedValue([
      researchJob("succeeded", backtestResult),
    ]);
    apiMocks.promoteStrategyVersion.mockResolvedValue({
      id: "promotion-1",
      owner_user_id: "user-1",
      strategy_version_id: "strategy-version-1",
      exploration_research_run_id: "exploration-run-1",
      validation_research_run_id: "research-run-1",
      validation_review_version: 1,
      status: "promoted",
      policy_version: "personal-medium-low-frequency-validation-v2",
      code_hash: "f".repeat(64),
      evidence: {},
      promoted_at: "2026-07-19T16:00:00+08:00",
      promoted_by_user_id: "user-1",
      revoked_at: null,
      revocation_reason: null,
      created_at: "2026-07-19T16:00:00+08:00",
    });
    const { result } = renderHook(() => usePythonResearchJobs("access-token"));

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    await act(async () => {
      await result.current.promoteResearchStrategyVersion(
        result.current.researchRun!,
        {
          exploration_research_run_id: "exploration-run-1",
          strategy_code: "medium_frequency",
          strategy_name: "中低频策略",
          version: "1.0.0",
          note: "双路径扫描与样本外验收均已复核。",
        },
      );
    });

    expect(apiMocks.promoteStrategyVersion).toHaveBeenCalledWith(
      "access-token",
      "research-run-1",
      expect.objectContaining({
        exploration_research_run_id: "exploration-run-1",
        version: "1.0.0",
      }),
    );
    expect(result.current.strategyPromotion?.status).toBe("promoted");
  });
});
